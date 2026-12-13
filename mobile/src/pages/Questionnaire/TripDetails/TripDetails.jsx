import React, { useRef, useState } from 'react';

import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  TextInput,
  KeyboardAvoidingView,
  ActivityIndicator,
  Alert,
  Keyboard,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { useRouter } from 'expo-router';
import { useDispatch, useSelector } from 'react-redux';

import {
  Ionicons,
  MaterialCommunityIcons,
  Feather,
} from '@expo/vector-icons';

import {
  createTrip,
  getAiServiceUrl,
} from '../../../services/travelProfileApi';
import { saveTrip } from '../../../services/preferencesStorage';
import { setTrip } from '../../../store/preferencesSlice';

const MONTHS = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
];

const DAY_MS = 24 * 60 * 60 * 1000;

const today = () => {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), now.getDate());
};

const addDays = (date, days) =>
  new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);

const nightsBetween = (from, to) =>
  Math.round((to.getTime() - from.getTime()) / DAY_MS);

const formatDate = (date) =>
  `${MONTHS[date.getMonth()]} ${date.getDate()}, ${date.getFullYear()}`;

const toIsoDate = (date) => {
  const pad = (value) => String(value).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
};

const CURRENCY_SYMBOLS = { EUR: '€', MAD: 'MAD', USD: '$' };

const BUDGET_RANGES = {
  EUR: { min: 500, max: 4000, step: 50 },
  MAD: { min: 5000, max: 45000, step: 500 },
  USD: { min: 550, max: 4400, step: 50 },
};

const MAX_BUDGET = 10_000_000;

const DEFAULT_BUDGET_POSITION = 0.27;

const budgetFromPosition = (position, currency) => {
  const { min, max, step } = BUDGET_RANGES[currency];
  return Math.round((min + position * (max - min)) / step) * step;
};

const formatAmount = (amount) =>
  String(Math.round(amount)).replace(/\B(?=(\d{3})+(?!\d))/g, ',');

const formatMoney = (amount, currency) =>
  `${formatAmount(amount)} ${CURRENCY_SYMBOLS[currency]}`;

function BudgetSlider({ position, onChange }) {
  const [trackWidth, setTrackWidth] = useState(0);
  const THUMB = 20;

  const update = (x) => {
    if (trackWidth <= 0) return;
    onChange(Math.min(1, Math.max(0, x / trackWidth)));
  };

  return (
    <View
      onLayout={(event) => setTrackWidth(event.nativeEvent.layout.width)}
      onStartShouldSetResponder={() => true}
      onMoveShouldSetResponder={() => true}
      onResponderTerminationRequest={() => false}
      onResponderGrant={(event) => update(event.nativeEvent.locationX)}
      onResponderMove={(event) => update(event.nativeEvent.locationX)}
      className="h-8 justify-center"
    >
      <View pointerEvents="none" className="h-2 w-full bg-gray-200 rounded-full">
        <View
          className="h-2 bg-[#8b5a42] rounded-full"
          style={{ width: `${position * 100}%` }}
        />
      </View>
      <View
        pointerEvents="none"
        className="absolute w-5 h-5 bg-[#4b2e1e] rounded-full border-2 border-white"
        style={{ left: position * trackWidth - THUMB / 2 }}
      />
    </View>
  );
}

const showMessage = (title, message) => {
  if (Platform.OS === 'web') {
    window.alert(`${title}\n\n${message}`);
  } else {
    Alert.alert(title, message);
  }
};

function DayButton({ icon, onPress, disabled }) {
  return (
    <TouchableOpacity
      onPress={onPress}
      disabled={disabled}
      className={`w-7 h-7 rounded-full border border-gray-300 items-center justify-center ${
        disabled ? 'opacity-30' : 'opacity-100'
      }`}
    >
      <Feather name={icon} size={14} color="#4b2e1e" />
    </TouchableOpacity>
  );
}

export default function TripDetails() {

  const router = useRouter();
  const dispatch = useDispatch();
  const userId = useSelector((state) => state.auth.user?.id);
  // Préférences déjà données : on ne repose que les questions du séjour.
  const hasPreferences = useSelector((state) => state.preferences.avoidTags !== null);

  const [departureDate, setDepartureDate] = useState(() => addDays(today(), 7));
  const [returnDate, setReturnDate] = useState(() => addDays(today(), 14));
  const [adults, setAdults] = useState(2);
  const [children, setChildren] = useState(0);
  const [currency, setCurrency] = useState('EUR');
  const [budgetPosition, setBudgetPosition] = useState(DEFAULT_BUDGET_POSITION);
  const [exactAmountText, setExactAmountText] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const scrollRef = useRef(null);

  const nights = nightsBetween(departureDate, returnDate);
  const days = nights + 1;

  const budgetRange = BUDGET_RANGES[currency];
  const sliderAmount = budgetFromPosition(budgetPosition, currency);

  const isAtMax = budgetPosition >= 1;
  const exactAmount = Number(exactAmountText.replace(/[\s,]/g, ''));
  const exactEntered = isAtMax && exactAmountText.trim() !== '';
  const exactIsValid =
    Number.isFinite(exactAmount) && exactAmount >= budgetRange.max && exactAmount <= MAX_BUDGET;
  const budgetAmount = exactEntered && exactIsValid ? exactAmount : sliderAmount;

  const changeCurrency = (next) => {
    setCurrency(next);
    setExactAmountText('');
  };

  const changeDeparture = (delta) => {
    const next = addDays(departureDate, delta);
    if (next < today()) return;
    setDepartureDate(next);
    if (returnDate < next) setReturnDate(next);
  };

  const changeReturn = (delta) => {
    const next = addDays(returnDate, delta);
    if (next < departureDate) return;
    setReturnDate(next);
  };

  const handleNext = async () => {
    Keyboard.dismiss();
    if (isSubmitting) return;

    if (exactEntered && !exactIsValid) {
      showMessage(
        'Invalid amount',
        `Enter an amount of at least ${formatMoney(budgetRange.max, currency)}, or leave the field empty.`
      );
      return;
    }

    setIsSubmitting(true);
    try {
      const trip = await createTrip({
        departure_date: toIsoDate(departureDate),
        return_date: toIsoDate(returnDate),
        travelers: { adults, children },
        budget: { amount: budgetAmount, currency },
      });

      const savedTrip = {
        tripId: trip.trip_id,
        departureDate: toIsoDate(departureDate),
        returnDate: toIsoDate(returnDate),
        days,
      };
      dispatch(setTrip(savedTrip));
      await saveTrip(userId, savedTrip).catch((e) => console.warn('Could not save the trip:', e));

      if (hasPreferences) {
        router.dismissTo('/recommendations');
      } else {
        router.push({
          pathname: '/questionnaire/preferences',
          params: { tripId: trip.trip_id },
        });
      }
    } catch (error) {
      console.warn('Could not save the trip:', error);
      showMessage(
        'Trip not saved',
        `Could not reach the service (${getAiServiceUrl()}). ` +
          'Make sure it is running, then try again.'
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <SafeAreaView className="flex-1 bg-background">

      <View className="px-5 pt-4 pb-2 flex-row items-center justify-between">

        <TouchableOpacity
          onPress={() => router.back()}
          className="w-10 h-10 rounded-full border border-gray-200 bg-white items-center justify-center"
        >
          <Ionicons name="arrow-back" size={20} color="#4b3621" />
        </TouchableOpacity>

        <View className="items-center">
          <Text className="text-xs font-bold text-[#4b3621] uppercase tracking-wider">
            Section 1 • Trip details
          </Text>

          <Text className="text-[10px] text-gray-500">
            Logistics
          </Text>
        </View>

        <View className="w-10 h-10" />

      </View>

      <View className="px-5 mt-2 mb-4">
        <View className="h-1 w-full bg-gray-200 rounded-full">
          <View className="h-1  bg-[#d1b8a8] rounded-full" />
        </View>
      </View>

      <KeyboardAvoidingView
        className="flex-1"
        behavior={Platform.OS === 'web' ? undefined : 'padding'}
      >

      <ScrollView
        ref={scrollRef}
        className="flex-1"
        contentContainerClassName="px-5 pb-[30px]"
        showsVerticalScrollIndicator={true}
        keyboardShouldPersistTaps="handled"
      >

        <Text className="items-center text-center text-3xl font-extrabold text-[#4b2e1e] uppercase leading-tight mt-2">
          Let&apos;s talk about your next trip
        </Text>

        <Text className="text-center text-gray-500 text-sm mt-3 mb-6 leading-relaxed">
          This information helps our AI shape your schedule
          and optimize your costs.
        </Text>

        <View className="mb-6">

          <View className="flex-row items-center mb-2">
            <Feather name="calendar" size={18} color="#4b2e1e" />

            <Text className="ml-2 text-[#4b2e1e] font-semibold">
              Dates & trip length
            </Text>
          </View>

          <View className="flex-row justify-between gap-3 mb-3">

            <View className="flex-1 border border-gray-200 bg-white rounded-2xl p-3">

              <Text className="text-gray-500 text-xs mb-1">
                Departure
              </Text>

              <View className="flex-row items-center">
                <MaterialCommunityIcons
                  name="airplane-takeoff"
                  size={16}
                  color="#c48b6a"
                />

                <Text className="ml-2 text-[#4b2e1e] font-bold text-sm">
                  {formatDate(departureDate)}
                </Text>
              </View>

              <View className="flex-row justify-between mt-2">
                <DayButton
                  icon="minus"
                  onPress={() => changeDeparture(-1)}
                  disabled={departureDate <= today()}
                />
                <DayButton icon="plus" onPress={() => changeDeparture(1)} disabled={false} />
              </View>

            </View>

            <View className="flex-1 border border-gray-200 bg-white rounded-2xl p-3">

              <Text className="text-gray-500 text-xs mb-1">
                Return
              </Text>

              <View className="flex-row items-center">
                <MaterialCommunityIcons
                  name="airplane-landing"
                  size={16}
                  color="#c48b6a"
                />

                <Text className="ml-2 text-[#4b2e1e] font-bold text-sm">
                  {formatDate(returnDate)}
                </Text>
              </View>

              <View className="flex-row justify-between mt-2">
                <DayButton
                  icon="minus"
                  onPress={() => changeReturn(-1)}
                  disabled={returnDate <= departureDate}
                />
                <DayButton icon="plus" onPress={() => changeReturn(1)} disabled={false} />
              </View>

            </View>

          </View>

          <View className="bg-[#e6f4ea] rounded-full flex-row justify-between items-center px-4 py-3">

            <View className="flex-row items-center">
              <Feather name="clock" size={14} color="#2e7d32" />

              <Text className="text-[#2e7d32] text-xs font-medium ml-2">
                Calculated length:
              </Text>
            </View>

            <Text className="text-[#2e7d32] text-xs font-bold">
              {days} day{days > 1 ? 's' : ''} / {nights} night{nights !== 1 ? 's' : ''}
            </Text>

          </View>

        </View>

        <View className="mb-6">

          <View className="flex-row items-center mb-2">
            <Ionicons name="people-outline" size={18} color="#4b2e1e" />

            <Text className="ml-2 text-[#4b2e1e] font-semibold">
              Travelers
            </Text>
          </View>

          <View className="border border-gray-200 bg-white rounded-2xl">

            <View className="flex-row justify-between items-center p-4 border-b border-gray-100">

              <View>
                <Text className="text-[#4b2e1e] font-bold text-base">
                  Adults
                </Text>

                <Text className="text-gray-400 text-xs">
                  12 years and older
                </Text>
              </View>

              <View className="flex-row items-center gap-4">

                <TouchableOpacity
                  onPress={() => setAdults(Math.max(1, adults - 1))}
                  className="w-8 h-8 rounded-full border border-gray-300 items-center justify-center"
                >
                  <Feather name="minus" size={16} color="#4b2e1e" />
                </TouchableOpacity>

                <Text className="text-[#4b2e1e] font-bold text-lg">
                  {adults}
                </Text>

                <TouchableOpacity
                  onPress={() => setAdults(adults + 1)}
                  className="w-8 h-8 rounded-full bg-[#4b2e1e] items-center justify-center"
                >
                  <Feather name="plus" size={16} color="white" />
                </TouchableOpacity>

              </View>
            </View>

            <View className="flex-row justify-between items-center p-4">

              <View>
                <Text className="text-[#4b2e1e] font-bold text-base">
                  Children
                </Text>

                <Text className="text-gray-400 text-xs">
                  Under 12
                </Text>
              </View>

              <View className="flex-row items-center gap-4">

                <TouchableOpacity
                  onPress={() => setChildren(Math.max(0, children - 1))}
                  className="w-8 h-8 rounded-full border border-gray-300 items-center justify-center"
                >
                  <Feather name="minus" size={16} color="#4b2e1e" />
                </TouchableOpacity>

                <Text className="text-[#4b2e1e] font-bold text-lg">
                  {children}
                </Text>

                <TouchableOpacity
                  onPress={() => setChildren(children + 1)}
                  className="w-8 h-8 rounded-full border border-gray-300 items-center justify-center"
                >
                  <Feather name="plus" size={16} color="#4b2e1e" />
                </TouchableOpacity>

              </View>
            </View>

          </View>
        </View>

        <View className="mb-6">

          <View className="flex-row justify-between items-center mb-3">

            <View className="flex-row items-center">
              <Ionicons name="wallet-outline" size={18} color="#4b2e1e" />

              <Text className="ml-2 text-[#4b2e1e] font-semibold">
                Estimated total budget
              </Text>
            </View>

            <View className="flex-row bg-white border border-gray-200 rounded-full p-1">

              {['EUR', 'MAD', 'USD'].map((item) => (

                <TouchableOpacity
                  key={item}
                  onPress={() => changeCurrency(item)}
                  className={`px-3 py-1 rounded-full ${
                    currency === item ? 'bg-[#4b2e1e]' : ''
                  }`}
                >
                  <Text
                    className={`text-xs font-bold ${
                      currency === item ? 'text-white' : 'text-gray-500'
                    }`}
                  >
                    {item === 'EUR' ? '€' : item === 'MAD' ? 'MAD' : '$'}
                  </Text>
                </TouchableOpacity>

              ))}

            </View>

          </View>

          <View className="border border-gray-200 bg-white rounded-2xl p-4">

            <View className="flex-row justify-between items-end mb-4">

              <Text className="text-[#4b2e1e] font-medium">
                Comfort range
              </Text>

              <Text className="text-2xl font-extrabold text-[#4b2e1e]">
                {formatMoney(budgetAmount, currency)}
                {isAtMax && !(exactEntered && exactIsValid) ? ' +' : ''}
              </Text>

            </View>

            <BudgetSlider position={budgetPosition} onChange={setBudgetPosition} />

            <View className="flex-row justify-between mt-2">

              <Text className="text-gray-400 text-[10px]">
                Budget ({formatMoney(budgetRange.min, currency)})
              </Text>

              <Text className="text-gray-400 text-[10px]">
                Balanced
              </Text>

              <Text className="text-gray-400 text-[10px]">
                Luxury ({formatMoney(budgetRange.max, currency)} +)
              </Text>

            </View>

            {isAtMax && (
              <View className="mt-4">

                <Text className="text-[#4b2e1e] text-xs font-medium mb-2">
                  Higher budget? Exact amount (optional)
                </Text>

                <View className="flex-row items-center border border-gray-200 rounded-xl px-3">
                  <TextInput
                    value={exactAmountText}
                    onChangeText={setExactAmountText}
                    onFocus={() =>
                      setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 300)
                    }
                    placeholder={`e.g. ${formatAmount(budgetRange.max * 3)}`}
                    placeholderTextColor="#9ca3af"
                    keyboardType="numeric"
                    returnKeyType="done"
                    maxLength={12}
                    className="flex-1 py-3 text-lg font-bold text-[#4b2e1e]"
                  />
                  <Text className="text-base font-bold text-gray-500 ml-2">
                    {CURRENCY_SYMBOLS[currency]}
                  </Text>
                </View>

                {exactEntered && !exactIsValid && (
                  <Text className="text-red-600 text-xs mt-2">
                    At least {formatMoney(budgetRange.max, currency)}.
                  </Text>
                )}

              </View>
            )}

          </View>
        </View>

      </ScrollView>

      <View
        className="px-5 pt-4 pb-3 border-t border-gray-100 bg-background"
      >

        <TouchableOpacity
          activeOpacity={0.8}
          onPress={handleNext}
          disabled={isSubmitting}
          className={`bg-[#4b2e1e] rounded-full py-4 flex-row items-center justify-center ${
            isSubmitting ? 'opacity-70' : 'opacity-100'
          }`}
        >

          <Text className="text-white font-bold text-base mr-2">
            {isSubmitting ? 'Saving...' : hasPreferences ? 'Continue' : 'Next'}
          </Text>

          {isSubmitting ? (
            <ActivityIndicator size="small" color="white" />
          ) : (
            <Feather name="arrow-right" size={20} color="white" />
          )}

        </TouchableOpacity>

      </View>

      </KeyboardAvoidingView>

    </SafeAreaView>
  );
}

import React, { useEffect, useState } from "react";
import { View, Text, ScrollView, TouchableOpacity, Image, ActivityIndicator, Alert, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useSelector } from "react-redux";
import { Ionicons } from "@expo/vector-icons";

import { fetchPlan, getRecommendationServiceUrl } from "../../services/recommendationApi";
import { SourcesLink } from "../Recommendations/Credits";
import PlaceDetailsSheet from "../Recommendations/PlaceDetailsSheet";
import { categoryOf } from "../Recommendations/placeLabels";
import { downloadPlanPdf } from "./planPdf";

const MIN_DAYS = 1;
const MAX_DAYS = 14;
const DEFAULT_DAYS = 3;

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const clampDays = (value) => Math.min(MAX_DAYS, Math.max(MIN_DAYS, Math.round(value)));

const todayIso = () => {
  const now = new Date();
  const pad = (value) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
};

/** "2027-03-10" → "Wed, Mar 10" */
const formatDay = (iso) => {
  const [year, month, day] = iso.split("-").map(Number);
  const date = new Date(year, month - 1, day);
  return `${WEEKDAYS[date.getDay()]}, ${MONTHS[date.getMonth()]} ${day}`;
};

const MEAL_LABELS = { lunch: "Lunch", dinner: "Dinner" };

function TravelLine({ travel }) {
  if (!travel) return null;
  const walking = travel.mode === "walk";
  return (
    <View className="flex-row items-center ml-[58px] my-1">
      <Ionicons name={walking ? "walk-outline" : "car-outline"} size={13} color="#9CA3AF" />
      <Text className="text-[11px] text-gray-400 ml-1">
        {travel.minutes} min {walking ? "walk" : "by taxi"} · {travel.km} km
      </Text>
    </View>
  );
}

function Thumb({ place, icon }) {
  const [failed, setFailed] = useState(false);
  const uri = place?.photo?.thumb_url;
  if (!uri || failed) {
    return (
      <View className="w-12 h-12 rounded-xl bg-[#EFE7DD] items-center justify-center">
        <Ionicons name={icon} size={20} color="#A67A5A" />
      </View>
    );
  }
  return (
    <Image
      source={{ uri }}
      className="w-12 h-12 rounded-xl bg-[#EFE7DD]"
      resizeMode="cover"
      onError={() => setFailed(true)}
    />
  );
}

function PlanItem({ item, onOpen }) {
  const { place } = item;
  let icon;
  let title;
  let subtitle;

  if (item.type === "visit") {
    const category = categoryOf(place);
    icon = category.icon;
    title = place.name;
    subtitle = `${category.label} · ${item.duration_min} min`;
    if (place.includes?.length) subtitle += ` · incl. ${place.includes.join(", ")}`;
  } else if (item.type === "meal") {
    icon = "restaurant-outline";
    title = place ? place.name : `${MEAL_LABELS[item.meal]} near the site`;
    subtitle = place ? `${MEAL_LABELS[item.meal]} · ${categoryOf(place).label}` : "Local restaurant of your choice";
  } else if (item.type === "return") {
    icon = "car-outline";
    title = item.label;
    subtitle = `${item.duration_min} min by taxi`;
  } else {
    icon = "cafe-outline";
    title = item.label;
    subtitle = `${item.duration_min} min`;
  }

  const content = (
    <View className="flex-row items-center">
      <View className="w-[50px]">
        <Text className="text-[13px] font-bold text-[#4b2e1e]">{item.start}</Text>
        <Text className="text-[10px] text-gray-400">{item.end}</Text>
      </View>
      <View className="w-2 h-2 rounded-full bg-[#9A5B2B] mr-3" />
      {place || item.type === "meal" ? (
        <Thumb place={place} icon={icon} />
      ) : (
        <View className="w-12 h-12 rounded-xl bg-[#F6F1EB] items-center justify-center">
          <Ionicons name={icon} size={20} color="#A67A5A" />
        </View>
      )}
      <View className="flex-1 ml-3">
        <Text className="text-[14px] font-semibold text-[#4b2e1e]" numberOfLines={2}>
          {title}
        </Text>
        <Text className="text-[11px] text-gray-500 mt-0.5">{subtitle}</Text>
        {item.selected && (
          <View className="self-start flex-row items-center bg-[#EFE7DD] rounded-full px-2 py-0.5 mt-1">
            <Ionicons name="heart" size={10} color="#9A5B2B" />
            <Text className="text-[10px] font-bold text-[#9A5B2B] ml-1">Your pick</Text>
          </View>
        )}
      </View>
      {place && <Ionicons name="chevron-forward" size={16} color="#C4B5A5" />}
    </View>
  );

  return (
    <View>
      {item.type !== "return" && <TravelLine travel={item.travel} />}
      {place ? (
        <TouchableOpacity activeOpacity={0.7} onPress={() => onOpen(place)} className="py-1.5">
          {content}
        </TouchableOpacity>
      ) : (
        <View className="py-1.5">{content}</View>
      )}
    </View>
  );
}

function DayCard({ day, onOpen }) {
  return (
    <View className="bg-white rounded-2xl border border-gray-200 p-4 mb-4">
      <View className="flex-row items-center justify-between">
        <Text className="text-[11px] font-bold uppercase tracking-[0.6px] text-[#9A5B2B]">
          Day {day.day}
          {day.date ? ` · ${formatDay(day.date)}` : ""}
        </Text>
        {day.excursion && (
          <View className="bg-[#e6f4ea] rounded-full px-2 py-0.5">
            <Text className="text-[10px] font-bold text-[#2e7d32]">Day trip</Text>
          </View>
        )}
      </View>
      <Text className="text-[16px] font-bold text-[#4b2e1e] mt-1 mb-2">{day.title}</Text>
      <Text className="text-[11px] text-gray-400 mb-1">Starting from {day.start_from}</Text>
      {day.items.map((item, index) => (
        <PlanItem key={`${item.type}-${index}`} item={item} onOpen={onOpen} />
      ))}
    </View>
  );
}

function DaysStepper({ days, onChange, disabled }) {
  const button = (icon, next, isDisabled) => (
    <TouchableOpacity
      onPress={() => onChange(next)}
      disabled={disabled || isDisabled}
      className={`w-9 h-9 rounded-full border border-gray-300 items-center justify-center ${
        disabled || isDisabled ? "opacity-30" : ""
      }`}
    >
      <Ionicons name={icon} size={16} color="#4b2e1e" />
    </TouchableOpacity>
  );
  return (
    <View className="flex-row items-center">
      {button("remove", days - 1, days <= MIN_DAYS)}
      <Text className="text-[14px] font-bold text-[#4b2e1e] mx-3 min-w-[56px] text-center">
        {days} day{days > 1 ? "s" : ""}
      </Text>
      {button("add", days + 1, days >= MAX_DAYS)}
    </View>
  );
}

/**
 * Plan de séjour jour par jour.
 *  - ?ids=way/1,node/2 : lieux choisis dans les recommandations, tous inclus dans le plan ;
 *  - sans ids          : plan construit seulement à partir du questionnaire.
 * Durée : celle du séjour saisi (Trip details), modifiable ici.
 */
export default function PlanPage() {
  const router = useRouter();
  const { ids } = useLocalSearchParams();
  const { avoidTags, trip } = useSelector((state) => state.preferences);

  const selectedKey = typeof ids === "string" ? ids : "";
  const tagsKey = (avoidTags ?? []).join(",");
  const startDate = trip?.departureDate && trip.departureDate >= todayIso() ? trip.departureDate : null;

  const [days, setDays] = useState(() => clampDays(trip?.days ?? DEFAULT_DAYS));
  const [plan, setPlan] = useState(null);
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [reloadKey, setReloadKey] = useState(0);
  const [detailsPlace, setDetailsPlace] = useState(null);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;

    fetchPlan({
      avoidTags: tagsKey ? tagsKey.split(",") : [],
      days,
      startDate,
      selectedPlaceIds: selectedKey ? selectedKey.split(",") : [],
    })
      .then((result) => {
        if (!cancelled) setPlan(result);
      })
      .catch((e) => {
        console.warn("Plan unavailable:", e);
        if (!cancelled) {
          setError(
            e.status === 404
              ? "The recommendation service is out of date: restart it to enable plans, then try again."
              : `Could not reach the recommendation service (${getRecommendationServiceUrl()}). ` +
                  "Make sure it is running, then try again."
          );
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [tagsKey, selectedKey, days, startDate, reloadKey]);

  const reload = () => {
    setIsLoading(true);
    setError("");
    setReloadKey((key) => key + 1);
  };

  const download = async () => {
    if (isSaving) return;
    setIsSaving(true);
    try {
      await downloadPlanPdf(plan);
    } catch (e) {
      console.warn("Plan PDF unavailable:", e);
      const message = "The PDF could not be created. Please try again.";
      if (Platform.OS === "web") window.alert(message);
      else Alert.alert("Download failed", message);
    } finally {
      setIsSaving(false);
    }
  };

  const changeDays = (next) => {
    setIsLoading(true);
    setError("");
    setDays(clampDays(next));
  };

  let content;
  if (isLoading) {
    content = (
      <View className="flex-1 items-center justify-center px-10">
        <ActivityIndicator size="large" color="#4b2e1e" />
        <Text className="text-sm text-gray-500 text-center mt-4">Building your plan...</Text>
      </View>
    );
  } else if (error) {
    content = (
      <View className="flex-1 items-center justify-center px-8">
        <Ionicons name="cloud-offline-outline" size={40} color="#A67A5A" />
        <Text className="text-sm text-gray-500 text-center mt-3 mb-5">{error}</Text>
        <TouchableOpacity className="bg-[#4b2e1e] rounded-full px-6 py-3" onPress={reload}>
          <Text className="text-white font-bold">Try again</Text>
        </TouchableOpacity>
      </View>
    );
  } else {
    const { summary, pace } = plan;
    const notes = [
      summary.selected > 0 &&
        (summary.selected_included > 1
          ? `Includes all ${summary.selected_included} places you picked, plus ${summary.added} we added.`
          : `Includes the place you picked, plus ${summary.added} we added.`),
      pace.relaxed && "Relaxed pace: fewer visits and free time each afternoon.",
      pace.outdoor_in_the_morning && "Outdoor places are scheduled in the morning, before the heat.",
      plan.base && `Each day starts from ${plan.base.name}.`,
    ].filter(Boolean);
    const tips = plan.itinerary_constraints || [];

    content = (
      <ScrollView className="flex-1" contentContainerClassName="px-5 pb-[30px]" showsVerticalScrollIndicator={false}>
        <Text className="text-[26px] font-extrabold text-[#4b2e1e] uppercase text-center leading-8 mt-2">
          Your Marrakech plan
        </Text>

        <TouchableOpacity
          onPress={download}
          disabled={isSaving}
          className="self-center flex-row items-center rounded-full bg-[#4b2e1e] px-5 py-2.5 mt-3"
          accessibilityLabel="Download the plan as a PDF"
        >
          {isSaving ? (
            <ActivityIndicator size="small" color="#FFFFFF" />
          ) : (
            <Ionicons name="download-outline" size={16} color="#FFFFFF" />
          )}
          <Text className="text-white font-bold text-[13px] ml-2">
            {isSaving ? "Preparing the PDF..." : "Download my plan (PDF)"}
          </Text>
        </TouchableOpacity>

        {notes.length > 0 && (
          <View className="bg-[#EFE7DD] rounded-2xl px-4 py-3 mt-4">
            {notes.map((note) => (
              <Text key={note} className="text-xs text-[#4b2e1e] leading-[18px]">
                • {note}
              </Text>
            ))}
          </View>
        )}

        {tips.length > 0 && (
          <View className="bg-[#e6f4ea] rounded-2xl px-4 py-3 mt-3">
            {tips.map((item) => (
              <Text key={item.tag} className="text-[#2e7d32] text-xs leading-[18px]">
                • {item.constraint}
              </Text>
            ))}
          </View>
        )}

        {__DEV__ && plan.photos_note && (
          <Text className="text-[11px] text-gray-400 text-center mt-3">{plan.photos_note}</Text>
        )}

        <View className="mt-5">
          {plan.days.map((day) => (
            <DayCard key={day.day} day={day} onOpen={setDetailsPlace} />
          ))}
        </View>

        <SourcesLink text={plan.attribution} className="mt-2" />
      </ScrollView>
    );
  }

  return (
    <SafeAreaView className="flex-1 bg-background">
      <View className="flex-row items-center px-5 pt-4 pb-2">
        <TouchableOpacity
          onPress={() => router.back()}
          className="w-10 h-10 rounded-full border border-gray-200 bg-white items-center justify-center"
          accessibilityLabel="Back"
        >
          <Ionicons name="arrow-back" size={20} color="#4b3621" />
        </TouchableOpacity>
        <View className="flex-1 items-center">
          <Text className="text-xs font-bold tracking-[0.6px] uppercase text-[#4b3621]">My plan</Text>
          <Text className="text-[10px] text-gray-500 mt-0.5">
            {selectedKey ? "Built around your picks" : "Built from your answers"}
          </Text>
        </View>
        <View className="w-10 h-10" />
      </View>

      <View className="flex-row items-center justify-between px-5 py-2">
        <Text className="text-[13px] text-gray-500">Trip length</Text>
        <DaysStepper days={days} onChange={changeDays} disabled={isLoading} />
      </View>

      {content}

      <PlaceDetailsSheet place={detailsPlace} onClose={() => setDetailsPlace(null)} />
    </SafeAreaView>
  );
}

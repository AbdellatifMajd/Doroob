import React, { useState } from "react";
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  TextInput,
  Image,
  KeyboardAvoidingView,
  Keyboard,
  Platform,
  Alert,
  ActivityIndicator,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { useLocalSearchParams, useRouter } from "expo-router";
import { useDispatch, useSelector } from "react-redux";
import { setAvoidTags } from "../../../store/preferencesSlice";
import { savePreferences } from "../../../services/preferencesStorage";
import { Ionicons, Feather } from "@expo/vector-icons";

import {
  buildTravelPreferencesPayload,
  fetchTravelProfile,
  getAiServiceUrl,
  ServiceError,
} from "../../../services/travelProfileApi";

const QUESTIONS = [
  {
    id: 1,
    category: "PLACES AND SURROUNDINGS",
    title: "Which places and surroundings do you want to avoid?",
    subtitle: "The places, landscapes and atmospheres in and around Marrakech that don't suit you.",
    options: [
      {
        id: 1,
        title: "Very touristy, crowded sites",
        description: "Packed squares, queues and street hustlers, like Jemaa el-Fna square.",
        tags: ["crowds", "mass-tourism", "noise", "waiting"],
        image: "https://images.unsplash.com/photo-1587974928442-77dc3e0dba72?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 2,
        title: "Remote villages and isolated places",
        description: "Far from the city: few services, little comfort and weak phone signal.",
        tags: ["isolation", "rural", "basic-comfort", "long-journeys"],
        image: "https://images.unsplash.com/photo-1489749798305-4fea3ae63d43?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 3,
        title: "Desert and intense heat",
        description: "Dunes, long dirt tracks, sand and extreme temperatures.",
        tags: ["desert", "heat", "outdoors", "long-journeys"],
        image: "https://images.unsplash.com/photo-1473580044384-7ba9967e16a0?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 4,
        title: "Mountains and winding roads",
        description: "Altitude, cool weather, sharp bends and motion sickness.",
        tags: ["mountains", "altitude", "winding-roads", "long-journeys"],
        image: "https://images.unsplash.com/photo-1451337516015-6b6e9a44a8a3?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 5,
        title: "Places that serve alcohol",
        description: "Bars, rooftops and restaurants serving alcoholic drinks.",
        tags: ["alcohol", "nightlife"],
        image: "https://images.unsplash.com/photo-1510812431401-41d2bd2722f3?w=400&h=400&fit=crop&auto=format",
      },
    ],
  },
  {
    id: 2,
    category: "ACTIVITIES AND VISITS",
    title: "Which activities don't you want to do?",
    subtitle: "What tires you, makes you uncomfortable or doesn't interest you.",
    options: [
      {
        id: 6,
        title: "Physical effort",
        description: "Hikes, long walks, climbs and rough terrain.",
        tags: ["physical-effort", "walking", "outdoors"],
        image: "https://images.unsplash.com/photo-1551632811-561732d1e306?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 7,
        title: "Thrill activities",
        description: "Quad biking, buggies, hot-air balloons, zip lines and extreme sports.",
        tags: ["thrills", "speed", "risk"],
        image: "https://images.unsplash.com/photo-1489731254138-5401fb834d9c?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 8,
        title: "Animal rides",
        description: "Camel, horse, donkey or horse-drawn carriage rides.",
        tags: ["animals", "camels", "horses"],
        image: "https://images.unsplash.com/photo-1489493585363-d69421e0edd3?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 9,
        title: "Museums and cultural visits",
        description: "Monuments, museums, palaces and historical guided tours.",
        tags: ["museums", "monuments", "guided-tours"],
        image: "https://images.unsplash.com/photo-1564399579883-451a5d44ec08?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 10,
        title: "Souks, shopping and haggling",
        description: "Busy market alleys, pushy sellers and bargaining over prices.",
        tags: ["souks", "shopping", "haggling", "crowds"],
        image: "https://images.unsplash.com/photo-1772203151689-9aef3e0396be?w=400&h=400&fit=crop&auto=format",
      },
    ],
  },
  {
    id: 3,
    category: "ACCOMMODATION AND GETTING AROUND",
    title: "Where don't you want to sleep, and how don't you want to travel?",
    subtitle: "The types of accommodation and transport that don't suit you.",
    options: [
      {
        id: 11,
        title: "Hostels and shared dorms",
        description: "Shared rooms, bunk beds and shared bathrooms.",
        tags: ["shared-rooms", "lack-of-privacy", "low-budget"],
        image: "https://images.unsplash.com/photo-1555854877-bab0e564b8d5?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 12,
        title: "Traditional riads",
        description: "Old houses in the medina: narrow stairs, often no elevator and no nearby parking.",
        tags: ["riads", "medina", "stairs"],
        image: "https://images.unsplash.com/photo-1761828122922-5a839ada5b76?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 13,
        title: "Bivouac and camping",
        description: "Nights in a tent, in the desert or the mountains, with basic comfort.",
        tags: ["camping", "desert", "outdoors", "basic-comfort"],
        image: "https://images.unsplash.com/photo-1504280390367-361c6d9f38f4?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 14,
        title: "Public transport",
        description: "Buses, shared grand taxis and often crowded trains.",
        tags: ["public-transport", "crowds", "waiting"],
        image: "https://images.unsplash.com/photo-1570125909232-eb263c188f7e?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 15,
        title: "Long car journeys",
        description: "More than 3 hours on the road in a single day.",
        tags: ["car", "long-journeys"],
        image: "https://images.unsplash.com/photo-1500530855697-b586d89ba3ee?w=400&h=400&fit=crop&auto=format",
      },
    ],
  },
  {
    id: 4,
    category: "PACE AND CONSTRAINTS",
    title: "Which constraints do you want to avoid?",
    subtitle: "Your pace and the way you like to visit during your stay.",
    options: [
      {
        id: 16,
        title: "Overloaded days",
        description: "Back-to-back visits with no breaks or free time.",
        tags: ["busy-schedule", "fatigue"],
        image: "https://images.unsplash.com/photo-1488646953014-85cb44e25828?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 17,
        title: "Very early wake-ups",
        description: "Departures before 8 a.m. for excursions.",
        tags: ["early-wake-up", "fatigue"],
        image: "https://images.unsplash.com/photo-1495364141860-b0d03eccd065?w=400&h=400&fit=crop&auto=format",
      },
      {
        id: 18,
        title: "Large group excursions",
        description: "Sharing visits with many strangers.",
        tags: ["groups", "crowds"],
        image: "https://images.unsplash.com/photo-1539635278303-d4002c07eae3?w=400&h=400&fit=crop&auto=format",
      },
    ],
  },
];

const showMessage = (title, message, onClose) => {
  if (Platform.OS === "web") {
    window.alert(`${title}

${message}`);
    onClose?.();
    return;
  }

  Alert.alert(title, message, [{ text: "OK", onPress: onClose }]);
};

export default function TravelPreferencesPage() {
  const router = useRouter();
  const dispatch = useDispatch();
  const userId = useSelector((state) => state.auth.user?.id);

  const { tripId } = useLocalSearchParams();

  const [currentStep, setCurrentStep] = useState(0);

  const [answers, setAnswers] = useState({});

  const [customOptions, setCustomOptions] = useState({});

  const [customInputs, setCustomInputs] = useState({});

  const [isSubmitting, setIsSubmitting] = useState(false);

  const currentQuestion = QUESTIONS[currentStep];

  const selectedOptions = answers[currentQuestion.id] || [];

  const progress = ((currentStep + 1) / QUESTIONS.length) * 100;

  const toggleOption = (optionId) => {
    setAnswers((previous) => {
      const currentAnswers = previous[currentQuestion.id] || [];

      const updatedAnswers = currentAnswers.includes(optionId)
        ? currentAnswers.filter((id) => id !== optionId)
        : [...currentAnswers, optionId];

      return {
        ...previous,
        [currentQuestion.id]: updatedAnswers,
      };
    });
  };

  const handleCustomSubmit = () => {
    const value = customInputs[currentQuestion.id]?.trim();

    if (!value) return;

    const newOption = {
      id: `custom-${Date.now()}`,
      title: value,
    };

    setCustomOptions((previous) => ({
      ...previous,
      [currentQuestion.id]: [
        ...(previous[currentQuestion.id] || []),
        newOption,
      ],
    }));

    setAnswers((previous) => ({
      ...previous,
      [currentQuestion.id]: [
        ...(previous[currentQuestion.id] || []),
        newOption.id,
      ],
    }));

    setCustomInputs((previous) => ({
      ...previous,
      [currentQuestion.id]: "",
    }));

    Keyboard.dismiss();
  };

  const removeCustomOption = (optionId) => {
    setCustomOptions((previous) => ({
      ...previous,
      [currentQuestion.id]: (previous[currentQuestion.id] || []).filter(
        (option) => option.id !== optionId
      ),
    }));

    setAnswers((previous) => ({
      ...previous,
      [currentQuestion.id]: (previous[currentQuestion.id] || []).filter(
        (id) => id !== optionId
      ),
    }));
  };

  const handleBack = () => {
    Keyboard.dismiss();

    if (currentStep > 0) {
      setCurrentStep((previous) => previous - 1);
    } else {
      router.back();
    }
  };

  const handleNext = async () => {
    Keyboard.dismiss();

    if (isSubmitting) return;

    if (currentStep < QUESTIONS.length - 1) {
      setCurrentStep((previous) => previous + 1);
      return;
    }

    const payload = buildTravelPreferencesPayload(
      QUESTIONS,
      answers,
      customOptions,
      customInputs,
      tripId
    );

    setIsSubmitting(true);

    try {
      const profile = await fetchTravelProfile(payload);

      // Les tags du profil (ce qu'il faut éviter) servent aux recommandations :
      // gardés pour l'onglet « Recommendations », même après redémarrage de l'app.
      dispatch(setAvoidTags(profile.tags));
      await savePreferences(userId, profile.tags).catch((e) =>
        console.warn("Could not save the preferences:", e)
      );

      // Retour aux onglets, sur « Recommendations »
      router.dismissTo("/recommendations");
    } catch (error) {
      console.warn("Travel profile unavailable:", error);

      if (error instanceof ServiceError && error.status === 404) {
        showMessage(
          "Trip not found",
          "Your trip details could not be found. Please start again from the Trip details page."
        );
      } else {
        showMessage(
          "Profile unavailable",
          `Could not reach the profile service (${getAiServiceUrl()}). ` +
            "Make sure it is running, then try again."
        );
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const isLastStep = currentStep === QUESTIONS.length - 1;

  return (
    <SafeAreaView className="flex-1 bg-background">
      <KeyboardAvoidingView
        className="flex-1"
        behavior={Platform.OS === "ios" ? "padding" : undefined}
      >
        <View className="flex-row items-center px-5 pt-4 pb-2">
          <TouchableOpacity
            className="w-10 h-10 rounded-full border border-gray-200 bg-white justify-center items-center"
            onPress={handleBack}
          >
            <Ionicons name="arrow-back" size={20} color="#4b3621" />
          </TouchableOpacity>

          <View className="flex-1 items-center">
            <Text className="text-xs font-bold tracking-[0.6px] uppercase text-[#4b3621]">
              Section 2 • Travel preferences
            </Text>
            <Text className="text-[10px] text-gray-500 mt-0.5">Things to avoid</Text>
          </View>

          <Text className="w-10 text-right text-xs font-bold text-[#4b3621]">
            {currentStep + 1}/{QUESTIONS.length}
          </Text>
        </View>

        <View className="px-5 mt-2 mb-4">
          <View className="h-1 bg-gray-200 rounded-[10px] overflow-hidden">
            <View
              className="h-1 bg-[#d1b8a8] rounded-[10px]"
              style={{ width: `${progress}%` }}
            />
          </View>

          <Text className="text-[11px] text-gray-500 text-right mt-1.5">
            {Math.round(progress)}% complete
          </Text>
        </View>

        <ScrollView
          key={currentQuestion.id}
          className="flex-1"
          contentContainerClassName="px-5 pb-[30px]"
          showsVerticalScrollIndicator={false}
          keyboardShouldPersistTaps="handled"
        >
          <View className="flex-row items-center justify-center mt-1 mb-2.5">
            <Ionicons name="leaf-outline" size={16} color="#4b2e1e" />

            <Text className="text-xs font-semibold text-[#4b2e1e] ml-1.5 tracking-[0.6px]">
              {currentQuestion.category}
            </Text>
          </View>

          <Text className="text-[26px] font-extrabold text-[#4b2e1e] uppercase text-center leading-8">
            {currentQuestion.title}
          </Text>

          <Text className="text-sm text-gray-500 text-center leading-[22px] mt-3">
            {currentQuestion.subtitle}
          </Text>

          <Text className="text-xs text-gray-400 text-center mt-2 mb-5">
            Multiple choices allowed · Optional question
          </Text>

          <View className="gap-3">
            {currentQuestion.options.map((option) => {
              const isSelected = selectedOptions.includes(option.id);

              return (
                <TouchableOpacity
                  key={option.id}
                  activeOpacity={0.85}
                  className={`flex-row items-center bg-white rounded-2xl p-2.5 min-h-[95px] ${
                    isSelected
                      ? "border-[1.5px] border-[#4b2e1e]"
                      : "border border-gray-200"
                  }`}
                  onPress={() => toggleOption(option.id)}
                >
                  <Image
                    source={{ uri: option.image }}
                    className="w-[70px] h-[70px] rounded-xl bg-gray-100"
                  />

                  <View className="flex-1 mx-3">
                    <Text className="text-[15px] font-bold text-[#4b2e1e] mb-1">
                      {option.title}
                    </Text>

                    <Text className="text-xs text-gray-500 leading-[17px]">
                      {option.description}
                    </Text>
                  </View>

                  <View
                    className={`w-6 h-6 rounded-full border items-center justify-center ${
                      isSelected ? "bg-[#4b2e1e] border-[#4b2e1e]" : "border-gray-300"
                    }`}
                  >
                    {isSelected && (
                      <Ionicons
                        name="checkmark"
                        size={15}
                        color="#FFFFFF"
                      />
                    )}
                  </View>
                </TouchableOpacity>
              );
            })}
          </View>

          <View className="mt-6">
            <Text className="text-[15px] font-semibold text-[#4b2e1e] mb-2.5">
              Anything else you want to avoid?
            </Text>

            <View className="flex-row items-center border border-gray-200 bg-white rounded-xl pl-3.5 pr-1.5 h-[50px]">
              <TextInput
                className="flex-1 h-full py-0 text-[14px] text-[#4b2e1e]"
                textAlignVertical="center"
                placeholder="Add your own answer..."
                placeholderTextColor="#A28C80"
                value={customInputs[currentQuestion.id] || ""}
                onChangeText={(value) =>
                  setCustomInputs((previous) => ({
                    ...previous,
                    [currentQuestion.id]: value,
                  }))
                }
                onSubmitEditing={handleCustomSubmit}
                returnKeyType="done"
              />

              <TouchableOpacity
                className="w-9 h-9 rounded-full bg-[#4b2e1e] items-center justify-center"
                onPress={handleCustomSubmit}
              >
                <Feather name="plus" size={21} color="#FFFFFF" />
              </TouchableOpacity>
            </View>

            {(customOptions[currentQuestion.id] || []).map((option) => (
              <View
                key={option.id}
                className="flex-row items-center justify-between bg-[#EFE7DD] px-3.5 py-2.5 rounded-full mt-2.5"
              >
                <Text className="text-[13px] text-[#4b2e1e] flex-1 mr-2.5">
                  {option.title}
                </Text>

                <TouchableOpacity
                  onPress={() => removeCustomOption(option.id)}
                >
                  <Ionicons
                    name="close-circle"
                    size={20}
                    color="#4b2e1e"
                  />
                </TouchableOpacity>
              </View>
            ))}
          </View>

          <Text className="text-xs text-gray-400 leading-[18px] mt-5 text-center">
            You can skip this question if none of the answers apply to you.
          </Text>
        </ScrollView>

        <View className="flex-row items-center px-5 pt-4 pb-3 bg-background border-t border-gray-100 gap-3">
          <TouchableOpacity
            className="flex-row items-center justify-center py-4 px-5 rounded-full border border-gray-200 bg-white gap-2"
            onPress={handleBack}
          >
            <Ionicons name="arrow-back" size={18} color="#4b2e1e" />
            <Text className="text-[#4b2e1e] text-base font-bold">Back</Text>
          </TouchableOpacity>

          <TouchableOpacity
            className={`flex-1 py-4 bg-[#4b2e1e] rounded-full flex-row items-center justify-center gap-2 ${
              isSubmitting ? "opacity-70" : "opacity-100"
            }`}
            onPress={handleNext}
            disabled={isSubmitting}
          >
            <Text className="text-white text-base font-bold">
              {isSubmitting
                ? "Creating your profile..."
                : isLastStep
                  ? "Confirm"
                  : "Next"}
            </Text>

            {isSubmitting ? (
              <ActivityIndicator size="small" color="#FFFFFF" />
            ) : (
              <Ionicons
                name={isLastStep ? "checkmark" : "arrow-forward"}
                size={19}
                color="#FFFFFF"
              />
            )}
          </TouchableOpacity>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

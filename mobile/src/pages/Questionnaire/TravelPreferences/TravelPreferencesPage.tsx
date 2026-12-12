import React, { useState } from "react";
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  SafeAreaView,
  TextInput,
  Image,
  KeyboardAvoidingView,
  Keyboard,
  Platform,
  StyleSheet,
  Alert,
  ActivityIndicator,
} from "react-native";

import { useLocalSearchParams, useRouter } from "expo-router";
import { Ionicons, Feather } from "@expo/vector-icons";

import {
  buildTravelPreferencesPayload,
  fetchTravelProfile,
  formatTravelProfileSummary,
  getAiServiceUrl,
  ServiceError,
} from "../../../services/travelProfileApi";

type Option = {
  id: number;
  title: string;
  description: string;
  tags: string[];
  image: string;
};

type Question = {
  id: number;
  category: string;
  title: string;
  subtitle: string;
  options: Option[];
};

type CustomOption = {
  id: string;
  title: string;
};

const QUESTIONS: Question[] = [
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

const showMessage = (title: string, message: string, onClose?: () => void): void => {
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

  const { tripId } = useLocalSearchParams<{ tripId?: string }>();

  const [currentStep, setCurrentStep] = useState<number>(0);

  const [answers, setAnswers] = useState<Record<number, (number | string)[]>>({});

  const [customOptions, setCustomOptions] = useState<
    Record<number, CustomOption[]>
  >({});

  const [customInputs, setCustomInputs] = useState<Record<number, string>>({});

  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);

  const currentQuestion = QUESTIONS[currentStep];

  const selectedOptions = answers[currentQuestion.id] || [];

  const progress = ((currentStep + 1) / QUESTIONS.length) * 100;

  const toggleOption = (optionId: number): void => {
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

  const handleCustomSubmit = (): void => {
    const value = customInputs[currentQuestion.id]?.trim();

    if (!value) return;

    const newOption: CustomOption = {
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

  const removeCustomOption = (optionId: string): void => {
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

  const handleBack = (): void => {
    Keyboard.dismiss();

    if (currentStep > 0) {
      setCurrentStep((previous) => previous - 1);
    } else {
      router.back();
    }
  };

  const handleNext = async (): Promise<void> => {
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

      const savedNote = tripId
        ? `\n\nSaved with your trip details:\nai-service/data/trips/${tripId}.json`
        : "\n\nNot saved: no trip linked.";

      showMessage("Your travel profile", formatTravelProfileSummary(profile) + savedNote, () => {
      });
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

  return (
    <SafeAreaView style={styles.container}>
      <KeyboardAvoidingView
        style={styles.keyboardContainer}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
      >
        <View style={styles.header}>
          <TouchableOpacity style={styles.backIcon} onPress={handleBack}>
            <Ionicons name="arrow-back" size={20} color="#4b3621" />
          </TouchableOpacity>

          <View style={styles.headerCenter}>
            <Text style={styles.headerTitle}>Section 2 • Travel preferences</Text>
            <Text style={styles.headerSubtitle}>Things to avoid</Text>
          </View>

          <Text style={styles.stepNumber}>
            {currentStep + 1}/{QUESTIONS.length}
          </Text>
        </View>

        <View style={styles.progressContainer}>
          <View style={styles.progressBackground}>
            <View
              style={[
                styles.progressFill,
                { width: `${progress}%` },
              ]}
            />
          </View>

          <Text style={styles.progressText}>
            {Math.round(progress)}% complete
          </Text>
        </View>

        <ScrollView
          key={currentQuestion.id}
          style={styles.scrollView}
          contentContainerStyle={styles.scrollContent}
          showsVerticalScrollIndicator={false}
          keyboardShouldPersistTaps="handled"
        >
          <View style={styles.categoryContainer}>
            <Ionicons name="leaf-outline" size={16} color="#4b2e1e" />

            <Text style={styles.categoryText}>
              {currentQuestion.category}
            </Text>
          </View>

          <Text style={styles.questionTitle}>
            {currentQuestion.title}
          </Text>

          <Text style={styles.questionSubtitle}>
            {currentQuestion.subtitle}
          </Text>

          <Text style={styles.selectionHint}>
            Multiple choices allowed · Optional question
          </Text>

          <View style={styles.optionsContainer}>
            {currentQuestion.options.map((option) => {
              const isSelected = selectedOptions.includes(option.id);

              return (
                <TouchableOpacity
                  key={option.id}
                  activeOpacity={0.85}
                  style={[
                    styles.optionCard,
                    isSelected && styles.optionCardSelected,
                  ]}
                  onPress={() => toggleOption(option.id)}
                >
                  <Image
                    source={{ uri: option.image }}
                    style={styles.optionImage}
                  />

                  <View style={styles.optionContent}>
                    <Text style={styles.optionTitle}>
                      {option.title}
                    </Text>

                    <Text style={styles.optionDescription}>
                      {option.description}
                    </Text>
                  </View>

                  <View
                    style={[
                      styles.checkCircle,
                      isSelected && styles.checkCircleSelected,
                    ]}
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

          <View style={styles.customContainer}>
            <Text style={styles.customTitle}>
              Anything else you want to avoid?
            </Text>

            <View style={styles.customInputContainer}>
              <TextInput
                style={styles.customInput}
                placeholder="Add your own answer..."
                placeholderTextColor="#A28C80"
                value={customInputs[currentQuestion.id] || ""}
                onChangeText={(value: string) =>
                  setCustomInputs((previous) => ({
                    ...previous,
                    [currentQuestion.id]: value,
                  }))
                }
                onSubmitEditing={handleCustomSubmit}
                returnKeyType="done"
              />

              <TouchableOpacity
                style={styles.addButton}
                onPress={handleCustomSubmit}
              >
                <Feather name="plus" size={21} color="#FFFFFF" />
              </TouchableOpacity>
            </View>

            {(customOptions[currentQuestion.id] || []).map((option) => (
              <View key={option.id} style={styles.customChip}>
                <Text style={styles.customChipText}>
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

          <Text style={styles.skipHint}>
            You can skip this question if none of the answers apply to you.
          </Text>
        </ScrollView>

        <View style={styles.footer}>
          <TouchableOpacity
            style={styles.previousButton}
            onPress={handleBack}
          >
            <Ionicons name="arrow-back" size={18} color="#4b2e1e" />
            <Text style={styles.previousButtonText}>Back</Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.nextButton, isSubmitting && styles.nextButtonDisabled]}
            onPress={handleNext}
            disabled={isSubmitting}
          >
            <Text style={styles.nextButtonText}>
              {isSubmitting
                ? "Creating your profile..."
                : currentStep === QUESTIONS.length - 1
                  ? "Confirm"
                  : "Next"}
            </Text>

            {isSubmitting ? (
              <ActivityIndicator size="small" color="#FFFFFF" />
            ) : (
              <Ionicons
                name={
                  currentStep === QUESTIONS.length - 1
                    ? "checkmark"
                    : "arrow-forward"
                }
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

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#FAF8F4" },
  keyboardContainer: { flex: 1 },

  header: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 20,
    paddingTop: 16,
    paddingBottom: 8,
  },
  backIcon: {
    width: 40,
    height: 40,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: "#E5E7EB",
    backgroundColor: "#FFFFFF",
    justifyContent: "center",
    alignItems: "center",
  },
  headerCenter: { flex: 1, alignItems: "center" },
  headerTitle: {
    fontSize: 12,
    fontWeight: "700",
    letterSpacing: 0.6,
    textTransform: "uppercase",
    color: "#4b3621",
  },
  headerSubtitle: { fontSize: 10, color: "#6B7280", marginTop: 2 },
  stepNumber: { width: 40, textAlign: "right", fontSize: 12, fontWeight: "700", color: "#4b3621" },

  progressContainer: { paddingHorizontal: 20, marginTop: 8, marginBottom: 16 },
  progressBackground: { height: 4, backgroundColor: "#E5E7EB", borderRadius: 10, overflow: "hidden" },
  progressFill: { height: 4, backgroundColor: "#d1b8a8", borderRadius: 10 },
  progressText: { fontSize: 11, color: "#6B7280", textAlign: "right", marginTop: 6 },

  scrollView: { flex: 1 },
  scrollContent: { paddingHorizontal: 20, paddingBottom: 30 },

  categoryContainer: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    marginTop: 4,
    marginBottom: 10,
  },
  categoryText: { fontSize: 12, fontWeight: "600", color: "#4b2e1e", marginLeft: 6, letterSpacing: 0.6 },

  questionTitle: {
    fontSize: 26,
    fontWeight: "800",
    color: "#4b2e1e",
    textTransform: "uppercase",
    textAlign: "center",
    lineHeight: 32,
  },
  questionSubtitle: { fontSize: 14, color: "#6B7280", textAlign: "center", lineHeight: 22, marginTop: 12 },
  selectionHint: { fontSize: 12, color: "#9CA3AF", textAlign: "center", marginTop: 8, marginBottom: 20 },

  optionsContainer: { gap: 12 },
  optionCard: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#FFFFFF",
    borderRadius: 16,
    padding: 10,
    borderWidth: 1,
    borderColor: "#E5E7EB",
    minHeight: 95,
  },
  optionCardSelected: { borderColor: "#4b2e1e", borderWidth: 1.5, backgroundColor: "#FAF6F3" },
  optionImage: { width: 70, height: 70, borderRadius: 12, backgroundColor: "#F3F4F6" },
  optionContent: { flex: 1, marginHorizontal: 12 },
  optionTitle: { fontSize: 15, fontWeight: "700", color: "#4b2e1e", marginBottom: 4 },
  optionDescription: { fontSize: 12, color: "#6B7280", lineHeight: 17 },
  checkCircle: {
    width: 24,
    height: 24,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "#D1D5DB",
    alignItems: "center",
    justifyContent: "center",
  },
  checkCircleSelected: { backgroundColor: "#4b2e1e", borderColor: "#4b2e1e" },

  customContainer: { marginTop: 24 },
  customTitle: { fontSize: 15, fontWeight: "600", color: "#4b2e1e", marginBottom: 10 },
  customInputContainer: {
    flexDirection: "row",
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#E5E7EB",
    backgroundColor: "#FFFFFF",
    borderRadius: 12,
    paddingLeft: 14,
    paddingRight: 6,
    height: 50,
  },
  customInput: { flex: 1, fontSize: 14, color: "#4b2e1e" },
  addButton: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: "#4b2e1e",
    alignItems: "center",
    justifyContent: "center",
  },
  customChip: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: "#EFE7DD",
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: 999,
    marginTop: 10,
  },
  customChipText: { fontSize: 13, color: "#4b2e1e", flex: 1, marginRight: 10 },

  skipHint: { fontSize: 12, color: "#9CA3AF", lineHeight: 18, marginTop: 20, textAlign: "center" },

  footer: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 20,
    paddingTop: 16,
    paddingBottom: 12,
    backgroundColor: "#FAF8F4",
    borderTopWidth: 1,
    borderTopColor: "#F3F4F6",
    gap: 12,
  },
  previousButton: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 16,
    paddingHorizontal: 20,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#E5E7EB",
    backgroundColor: "#FFFFFF",
    gap: 8,
  },
  previousButtonText: { color: "#4b2e1e", fontSize: 16, fontWeight: "700" },
  nextButton: {
    flex: 1,
    paddingVertical: 16,
    backgroundColor: "#4b2e1e",
    borderRadius: 999,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
  },
  nextButtonDisabled: { opacity: 0.7 },
  nextButtonText: { color: "#FFFFFF", fontSize: 16, fontWeight: "700" },
});

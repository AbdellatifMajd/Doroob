
import { View, Text } from "react-native";
import PrimaryButton from "../ui/PrimaryButton";

export default function RecommendationSection() {
  return (
    <View className="mb-10 gap-4">
      <Text className="text-center text-xs text-primary">
        A CONCRETE DAILY DILEMMA
      </Text>

      <Text className="text-center text-2xl font-bold">
        One Simple Question: What to eat in Marrakech tonight?
      </Text>

      <View className="gap-4 rounded-2xl border border-orange-200 bg-white p-5">
        <Text className="text-sm font-semibold text-dark">
          TRAVELER ASKS:
        </Text>
        <Text className="text-muted">
          Where can I taste real authentic Tanjia Marrakchia?
        </Text>

        <Text className="text-sm font-bold text-primary">
          DOROOB INSTANT PICK
        </Text>

        <Text className="text-lg font-bold text-dark">
          Chez Lamine Hadj Mustapha
        </Text>

        <Text className="text-sm text-muted">
          Authentic local cuisine, fair prices,
          and trusted recommendations.
        </Text>

        <PrimaryButton title="Open route & full menu breakdown" />
      </View>
    </View>
  );
}

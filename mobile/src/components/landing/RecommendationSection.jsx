import { View, Text } from "react-native";
import { useTranslation } from "react-i18next";
import PrimaryButton from "../ui/PrimaryButton";

export default function RecommendationSection() {
  const { t } = useTranslation();

  return (
    <View className="mb-10 gap-4">
      <Text className="text-center text-xs text-primary">
        {t("recommendation.label")}
      </Text>

      <Text className="text-center text-2xl font-bold">
        {t("recommendation.heading")}
      </Text>

      <View className="gap-4 rounded-2xl border border-orange-200 bg-white p-5">
        <Text className="text-sm font-semibold text-dark">
          {t("recommendation.travelerAsks")}
        </Text>

        <Text className="text-muted">
          {t("recommendation.question")}
        </Text>

        <Text className="text-sm font-bold text-primary">
          {t("recommendation.instantPick")}
        </Text>

        <Text className="text-lg font-bold text-dark">
          {t("recommendation.restaurant")}
        </Text>

        <Text className="text-sm text-muted">
          {t("recommendation.description")}
        </Text>

        <PrimaryButton title={t("recommendation.button")} />
      </View>
    </View>
  );
}
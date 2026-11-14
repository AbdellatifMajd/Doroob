import { View, Text, Pressable } from "react-native";
import { useTranslation } from "react-i18next";

export default function PhotoScannerSection() {
  const { t } = useTranslation();

  return (
    <View className="mb-12 gap-4">
      <Text className="text-xs text-primary">
        {t("photoScanner.label")}
      </Text>

      <Text className="text-2xl font-bold text-dark">
        {t("photoScanner.heading")}
      </Text>

      <Text className="text-muted">
        {t("photoScanner.description")}
      </Text>

      <View className="rounded-2xl bg-white p-5">
        <Text className="mb-4 font-bold text-dark">
          {t("photoScanner.matched")}
        </Text>

        <Text className="text-base font-semibold">
          {t("photoScanner.placeName")}
        </Text>

        <Text className="mt-2 text-sm text-muted">
          {t("photoScanner.placeDescription")}
        </Text>

        <Pressable className="mt-5 items-center rounded-xl border border-dashed border-primary p-6">
          <Text className="font-semibold text-primary">
            {t("photoScanner.uploadButton")}
          </Text>
        </Pressable>
      </View>
    </View>
  );
}
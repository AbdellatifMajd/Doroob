import { View, Text } from "react-native";
import { useTranslation } from "react-i18next";
import { comparisons } from "@/utils";

export default function ComparisonSection() {
  const { t } = useTranslation();

  return (
    <View className="mb-10 gap-4">
      <Text className="text-center text-xs text-primary">
        {t("comparison.label")}
      </Text>

      <Text className="text-center text-2xl font-bold">
        {t("comparison.heading")}
      </Text>

      {comparisons.map((section) => {
        const items = t(`comparison.${section.id}.items`, {
          returnObjects: true,
        });

        return (
          <View
            key={section.id}
            className="gap-3 rounded-2xl border border-orange-200 bg-white p-5"
          >
            <Text className={`font-bold ${section.color}`}>
              {t(`comparison.${section.id}.title`)}
            </Text>

            {Array.isArray(items) &&
              items.map((item, index) => (
                <Text key={index} className="text-sm text-dark">
                  <Text className={section.color}>
                    {section.symbol}{" "}
                  </Text>
                  {item}
                </Text>
              ))}
          </View>
        );
      })}
    </View>
  );
}
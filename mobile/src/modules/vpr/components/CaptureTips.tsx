import { Focus, Landmark, Sun } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { Text, View } from "react-native";
import { colors } from "./theme";

const TIPS = [
  { key: "tips.subject", icon: Landmark },
  { key: "tips.distance", icon: Focus },
  { key: "tips.sharp", icon: Sun },
] as const;

/** Discreet capture advice, shown before the first photo. */
export function CaptureTips() {
  const { t } = useTranslation("vpr");

  return (
    <View className="gap-2">
      <Text className="text-xs font-semibold uppercase tracking-wide text-muted">
        {t("tips.title")}
      </Text>
      {TIPS.map(({ key, icon: Icon }) => (
        <View key={key} className="flex-row items-center gap-3">
          <Icon size={16} color={colors.muted} />
          <Text className="flex-1 text-sm text-muted">{t(key)}</Text>
        </View>
      ))}
    </View>
  );
}

import { MapPin } from "lucide-react-native";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Text, View } from "react-native";
import { colors } from "../theme";

const USER_DOT = "#1A73E8";

interface Props {
  kind: "place" | "zone";
  showsUser: boolean;
}

/** Tells apart the photographed place, the uncertain area and the tourist. */
export function MapLegend({ kind, showsUser }: Props) {
  const { t } = useTranslation("vpr");

  return (
    <View className="flex-row flex-wrap gap-x-4 gap-y-2">
      {kind === "place" ? (
        <LegendItem label={t("map.legendPlace")}>
          <View className="h-6 w-6 items-center justify-center rounded-full" style={{ backgroundColor: colors.primary }}>
            <MapPin size={14} color={colors.surface} />
          </View>
        </LegendItem>
      ) : (
        <LegendItem label={t("map.legendZone")}>
          <View
            className="h-6 w-6 rounded-full"
            style={{ borderWidth: 2, borderColor: colors.primary, backgroundColor: colors.zoneFill }}
          />
        </LegendItem>
      )}
      {showsUser ? (
        <LegendItem label={t("map.legendYou")}>
          <View
            className="h-4 w-4 rounded-full"
            style={{ backgroundColor: USER_DOT, borderWidth: 2, borderColor: colors.surface }}
          />
        </LegendItem>
      ) : null}
    </View>
  );
}

function LegendItem({ label, children }: { label: string; children: ReactNode }) {
  return (
    <View className="flex-row items-center gap-2">
      {children}
      <Text className="text-sm text-dark">{label}</Text>
    </View>
  );
}

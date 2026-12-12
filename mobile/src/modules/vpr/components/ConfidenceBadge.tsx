import { CircleCheck, CircleHelp, TriangleAlert } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { Text, View } from "react-native";
import { Confidence } from "../types";
import { confidenceTone, toneColors } from "./theme";

const ICONS = { HIGH: CircleCheck, MEDIUM: CircleHelp, LOW: TriangleAlert } as const;
const LEVELS: Record<Confidence, number> = { HIGH: 3, MEDIUM: 2, LOW: 1 };

interface Props {
  confidence: Confidence;
  showHint?: boolean;
}

/**
 * Qualitative confidence decided by the backend. Shown with an icon, a label
 * and a 3-step meter, so it never relies on color alone.
 */
export function ConfidenceBadge({ confidence, showHint = false }: Props) {
  const { t } = useTranslation("vpr");
  const { fg, bg } = toneColors[confidenceTone[confidence]];
  const Icon = ICONS[confidence];
  const label = t(`confidence.${confidence}.label`);
  const hint = t(`confidence.${confidence}.hint`);

  return (
    <View accessible accessibilityLabel={`${label}. ${hint}`} className="gap-1.5">
      <View
        className="flex-row items-center gap-2 self-start rounded-full px-3 py-1.5"
        style={{ backgroundColor: bg }}
      >
        <Icon size={16} color={fg} />
        <Text className="text-sm font-semibold" style={{ color: fg }}>
          {label}
        </Text>
        <Meter level={LEVELS[confidence]} color={fg} />
      </View>
      {showHint ? <Text className="text-xs leading-4 text-muted">{hint}</Text> : null}
    </View>
  );
}

function Meter({ level, color }: { level: number; color: string }) {
  return (
    <View className="ml-1 flex-row items-end gap-0.5">
      {[1, 2, 3].map((step) => (
        <View
          key={step}
          style={{
            width: 4,
            height: 4 + step * 3,
            borderRadius: 2,
            backgroundColor: color,
            opacity: step <= level ? 1 : 0.25,
          }}
        />
      ))}
    </View>
  );
}

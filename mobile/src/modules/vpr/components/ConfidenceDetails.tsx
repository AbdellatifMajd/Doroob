import { useTranslation } from "react-i18next";
import { Text, View } from "react-native";
import { Confidence } from "../types";
import { confidenceTone, toneColors } from "./theme";

type Aspect = "visual" | "place" | "location";

interface Props {
  visual?: Confidence;
  place?: Confidence;
  location?: Confidence;
}

/**
 * Detail of the overall confidence, aspect by aspect: resemblance, identified place, position of
 * the photo. Qualitative levels only: never percentages, never raw similarity scores.
 */
export function ConfidenceDetails({ visual, place, location }: Props) {
  const { t } = useTranslation("vpr");
  const aspects = ([["visual", visual], ["place", place], ["location", location]] as const)
    .filter((aspect): aspect is readonly [Aspect, Confidence] => Boolean(aspect[1]));
  if (!aspects.length) return null;

  const summary = aspects.map(([key, level]) => `${t(`aspects.${key}`)} : ${t(`levels.${level}`)}`);

  return (
    <View accessible accessibilityLabel={summary.join(". ")} className="gap-1">
      <Text className="text-xs font-semibold uppercase tracking-wide text-muted">
        {t("match.detailsTitle")}
      </Text>
      {aspects.map(([key, level]) => (
        <View key={key} className="flex-row items-center justify-between gap-3">
          <Text className="text-sm text-dark">{t(`aspects.${key}`)}</Text>
          <Text className="text-sm font-semibold" style={{ color: toneColors[confidenceTone[level]].fg }}>
            {t(`levels.${level}`)}
          </Text>
        </View>
      ))}
    </View>
  );
}

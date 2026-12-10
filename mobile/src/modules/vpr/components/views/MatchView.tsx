import { Compass, Map as MapIcon, ScanSearch } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { Text, View } from "react-native";
import { MatchResult, Photo } from "../../types";
import { ConfidenceBadge } from "../ConfidenceBadge";
import { PhotoComparison, ViewerImage } from "../PhotoComparison";
import { ScreenLayout } from "../ScreenLayout";
import { Button } from "../ui/Button";

interface Props {
  photo: Photo;
  result: MatchResult;
  /** Absent when the result can't be placed reliably on a map. */
  onSeeOnMap?: () => void;
  onNewScan: () => void;
  onEnlarge: (image: ViewerImage) => void;
  /** Only provided when the tourist "discovery" module can open this place. */
  onDiscover?: () => void;
}

/** What the tourist needs: the place, a simple confidence, the map. Technical details stay in the logs. */
export function MatchView({ photo, result, onSeeOnMap, onNewScan, onEnlarge, onDiscover }: Props) {
  const { t } = useTranslation("vpr");
  const { place } = result;
  const category = place?.category
    ? t(`category.${place.category}`, { defaultValue: place.category })
    : null;

  return (
    <ScreenLayout
      actions={
        <>
          {onSeeOnMap ? <Button label={t("match.seeOnMap")} icon={MapIcon} onPress={onSeeOnMap} /> : null}
          <Button variant="secondary" label={t("match.newScan")} icon={ScanSearch} onPress={onNewScan} />
        </>
      }
    >
      <PhotoComparison photo={photo} reference={result.referenceImage} onEnlarge={onEnlarge} />

      <View className="gap-3 rounded-2xl border border-orange-100 bg-white p-4">
        <View className="gap-1">
          {category ? (
            <Text className="text-xs font-semibold uppercase tracking-wide text-primary">{category}</Text>
          ) : null}
          <Text accessibilityRole="header" className="text-2xl font-bold text-dark">
            {place?.name ?? t("match.unnamed")}
          </Text>
        </View>
        <ConfidenceBadge confidence={result.confidence} showHint />
        {onDiscover ? (
          <Button variant="ghost" label={t("match.discover")} icon={Compass} onPress={onDiscover} />
        ) : null}
      </View>
    </ScreenLayout>
  );
}

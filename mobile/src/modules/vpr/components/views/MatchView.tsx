import { Compass, Map as MapIcon, MapPin, ScanSearch } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { Text, View } from "react-native";
import { formatCoordinates } from "../../services/format";
import { MatchResult, Photo } from "../../types";
import { ConfidenceBadge } from "../ConfidenceBadge";
import { PhotoComparison, ViewerImage } from "../PhotoComparison";
import { ScreenLayout } from "../ScreenLayout";
import { colors } from "../theme";
import { Button } from "../ui/Button";

interface Props {
  photo: Photo;
  result: MatchResult;
  onSeeOnMap: () => void;
  onNewScan: () => void;
  onEnlarge: (image: ViewerImage) => void;
  /** Only provided when the tourist "discovery" module can open this place. */
  onDiscover?: () => void;
}

export function MatchView({ photo, result, onSeeOnMap, onNewScan, onEnlarge, onDiscover }: Props) {
  const { t } = useTranslation("vpr");
  const { place, confidence } = result;

  return (
    <ScreenLayout
      actions={
        <>
          <Button label={t("match.seeOnMap")} icon={MapIcon} onPress={onSeeOnMap} />
          <Button variant="secondary" label={t("match.newScan")} icon={ScanSearch} onPress={onNewScan} />
        </>
      }
    >
      <PhotoComparison photo={photo} reference={result.referenceImage} onEnlarge={onEnlarge} />

      <View className="gap-3 rounded-2xl border border-orange-100 bg-white p-4">
        <View className="gap-1">
          {place?.category ? (
            <Text className="text-xs font-semibold uppercase tracking-wide text-primary">
              {place.category}
            </Text>
          ) : null}
          <Text accessibilityRole="header" className="text-2xl font-bold text-dark">
            {place?.name ?? t("match.unnamed")}
          </Text>
          <View className="flex-row items-center gap-1.5">
            <MapPin size={14} color={colors.muted} />
            <Text selectable className="flex-1 text-sm text-muted">
              {result.locationLabel ?? formatCoordinates(result.location)}
            </Text>
          </View>
        </View>
        <ConfidenceBadge confidence={confidence} showHint />
        {onDiscover ? (
          <Button variant="ghost" label={t("match.discover")} icon={Compass} onPress={onDiscover} />
        ) : null}
      </View>

      <Text className="text-xs leading-4 text-muted">{t("match.disclaimer")}</Text>
    </ScreenLayout>
  );
}

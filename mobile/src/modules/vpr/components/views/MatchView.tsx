import { Compass, Map as MapIcon, MapPin, ScanSearch } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { Text, View } from "react-native";
import { formatCoordinates, formatDistance } from "../../services/format";
import { MatchResult, Photo } from "../../types";
import { ConfidenceBadge } from "../ConfidenceBadge";
import { ConfidenceDetails } from "../ConfidenceDetails";
import { PhotoComparison, ViewerImage } from "../PhotoComparison";
import { ScreenLayout } from "../ScreenLayout";
import { colors } from "../theme";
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
          <LocationLine result={result} />
          {place?.attribution ? <Text className="text-xs text-muted">{place.attribution}</Text> : null}
        </View>
        <ConfidenceBadge confidence={result.confidence} showHint />
        <ConfidenceDetails
          visual={result.visualConfidence}
          place={place ? result.placeConfidence : undefined}
          location={result.locationConfidence}
        />
        {onDiscover ? (
          <Button variant="ghost" label={t("match.discover")} icon={Compass} onPress={onDiscover} />
        ) : null}
      </View>

      <Text className="text-xs leading-4 text-muted">{t("match.disclaimer")}</Text>
    </ScreenLayout>
  );
}

/** Verified place location, or the area where the photo was taken: never mixed up. */
function LocationLine({ result }: { result: MatchResult }) {
  const { t, i18n } = useTranslation("vpr");
  const { place, estimatedCameraLocation } = result;

  let text = result.locationLabel ?? formatCoordinates(result.location);
  if (place?.location) {
    text = `${t("match.placeVerified")} · ${formatCoordinates(place.location)}`;
  } else if (estimatedCameraLocation) {
    const distance = formatDistance(estimatedCameraLocation.radiusMeters, i18n.language);
    text = t("match.estimatedArea", { distance });
  }

  return (
    <View className="flex-row items-center gap-1.5">
      <MapPin size={14} color={colors.muted} />
      <Text selectable className="flex-1 text-sm text-muted">{text}</Text>
    </View>
  );
}

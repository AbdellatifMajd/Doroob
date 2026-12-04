import { Camera, Map as MapIcon, MapPin } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { Text } from "react-native";
import { formatDistance } from "../../services/format";
import { PartialResult, Photo } from "../../types";
import { PhotoFrame } from "../PhotoFrame";
import { ScreenLayout } from "../ScreenLayout";
import { Button } from "../ui/Button";
import { StatusCard } from "../ui/StatusCard";

interface Props {
  photo: Photo;
  result: PartialResult;
  onAddPhoto: () => void;
  onSeeArea: () => void;
  onNewScan: () => void;
}

/** Uncertain result: the area is shown only if the backend provided one. */
export function PartialView({ photo, result, onAddPhoto, onSeeArea, onNewScan }: Props) {
  const { t, i18n } = useTranslation("vpr");
  const { area } = result;
  const message = area
    ? t("partial.withArea", { distance: formatDistance(area.radiusMeters, i18n.language) })
    : t("partial.withoutArea");

  return (
    <ScreenLayout
      actions={
        <>
          <Button label={t("partial.addPhoto")} icon={Camera} onPress={onAddPhoto} />
          <Button variant="secondary" label={t("partial.newScan")} onPress={onNewScan} />
        </>
      }
    >
      <PhotoFrame photo={photo} label={t("preview.photoLabel")} size="compact" />
      <StatusCard icon={MapPin} tone="warning" title={t("partial.title")} message={message}>
        <Text className="text-sm leading-5 text-dark">{t("partial.advice")}</Text>
        {area ? (
          <Button variant="secondary" label={t("partial.seeArea")} icon={MapIcon} onPress={onSeeArea} />
        ) : null}
      </StatusCard>
    </ScreenLayout>
  );
}

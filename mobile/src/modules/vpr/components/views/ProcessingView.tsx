import { X } from "lucide-react-native";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Text, View } from "react-native";
import { vprConfig } from "../../config";
import { Photo } from "../../types";
import { PhotoFrame } from "../PhotoFrame";
import { ScanOverlay } from "../ScanOverlay";
import { ScreenLayout } from "../ScreenLayout";
import { Button } from "../ui/Button";

interface Props {
  photo: Photo;
  onCancel: () => void;
}

export function ProcessingView({ photo, onCancel }: Props) {
  const { t } = useTranslation("vpr");
  const isSlow = useIsSlow(vprConfig.slowHintAfterMs);

  return (
    <ScreenLayout
      actions={<Button variant="secondary" label={t("processing.cancel")} icon={X} onPress={onCancel} />}
    >
      <PhotoFrame photo={photo} label={t("preview.photoLabel")}>
        <ScanOverlay />
      </PhotoFrame>
      <View accessibilityLiveRegion="polite" className="items-center gap-1 px-4">
        <Text className="text-center text-lg font-bold text-dark">{t("processing.title")}</Text>
        <Text className="text-center text-sm leading-5 text-muted">
          {isSlow ? t("processing.slow") : t("processing.subtitle")}
        </Text>
      </View>
    </ScreenLayout>
  );
}

/** True once the wait gets long: a reassuring message, never a fake progress. */
function useIsSlow(delayMs: number): boolean {
  const [isSlow, setIsSlow] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setIsSlow(true), delayMs);
    return () => clearTimeout(timer);
  }, [delayMs]);

  return isSlow;
}

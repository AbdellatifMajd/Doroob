import { Camera, ScanSearch } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { Pressable, Text, View } from "react-native";
import { CaptureTips } from "../CaptureTips";
import { ScreenLayout } from "../ScreenLayout";
import { colors } from "../theme";
import { Button } from "../ui/Button";

interface Props {
  onAddPhoto: () => void;
}

export function IdleView({ onAddPhoto }: Props) {
  const { t } = useTranslation("vpr");

  return (
    <ScreenLayout actions={<Button label={t("idle.addPhoto")} icon={Camera} onPress={onAddPhoto} />}>
      <Text className="text-base leading-6 text-muted">{t("idle.intro")}</Text>

      <Pressable
        onPress={onAddPhoto}
        accessibilityRole="button"
        accessibilityLabel={t("idle.dropzone")}
        accessibilityHint={t("idle.dropzoneHint")}
        className="min-h-[220px] flex-1 items-center justify-center gap-3 rounded-3xl border-2 border-dashed border-orange-200 bg-white p-6 active:bg-orange-50"
        style={{ maxHeight: 360 }}
      >
        <View className="h-16 w-16 items-center justify-center rounded-full bg-orange-50">
          <ScanSearch size={30} color={colors.primary} />
        </View>
        <Text className="text-center text-base font-semibold text-dark">{t("idle.dropzone")}</Text>
        <Text className="text-center text-sm text-muted">{t("idle.dropzoneHint")}</Text>
      </Pressable>

      <CaptureTips />
    </ScreenLayout>
  );
}

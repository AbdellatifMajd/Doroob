import type { LucideIcon } from "lucide-react-native";
import { Camera, ChevronRight, Images, Settings } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { Pressable, Text, View } from "react-native";
import type { PhotoSourceSheetProps } from "../hooks/usePhotoSource";
import { colors } from "./theme";
import { BottomSheet } from "./ui/BottomSheet";
import { Button } from "./ui/Button";

export function PhotoSourceSheet(props: PhotoSourceSheetProps) {
  const { visible, notice, onClose, onDismissed, onCamera, onLibrary, onOpenSettings } = props;
  const { t } = useTranslation("vpr");

  return (
    <BottomSheet
      visible={visible}
      onClose={onClose}
      onDismissed={onDismissed}
      title={t("source.title")}
    >
      {notice ? (
        <Text
          accessibilityLiveRegion="polite"
          className="mb-3 rounded-xl bg-orange-50 p-3 text-sm leading-5 text-dark"
        >
          {t(notice === "CAMERA_DENIED" ? "source.cameraDenied" : "source.pickFailed")}
        </Text>
      ) : null}

      <View className="gap-2">
        <SourceOption icon={Camera} label={t("source.camera")} onPress={onCamera} />
        <SourceOption icon={Images} label={t("source.library")} onPress={onLibrary} />
        {notice === "CAMERA_DENIED" ? (
          <SourceOption icon={Settings} label={t("source.openSettings")} onPress={onOpenSettings} />
        ) : null}
      </View>

      <View className="mt-2">
        <Button variant="ghost" label={t("source.cancel")} onPress={onClose} />
      </View>
    </BottomSheet>
  );
}

interface OptionProps {
  icon: LucideIcon;
  label: string;
  onPress: () => void;
}

function SourceOption({ icon: Icon, label, onPress }: OptionProps) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={label}
      className="min-h-[56px] flex-row items-center gap-4 rounded-2xl border border-orange-100 px-4 active:bg-orange-50"
    >
      <View className="h-10 w-10 items-center justify-center rounded-xl bg-orange-50">
        <Icon size={22} color={colors.primary} />
      </View>
      <Text className="flex-1 text-base font-semibold text-dark">{label}</Text>
      <ChevronRight size={18} color={colors.muted} />
    </Pressable>
  );
}

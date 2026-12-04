import { Image } from "expo-image";
import type { LucideIcon } from "lucide-react-native";
import { RefreshCw, ScanSearch, Trash2 } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { Pressable, Text, View } from "react-native";
import type { RefineContext } from "../../model/scannerMachine";
import { Photo } from "../../types";
import { PhotoFrame } from "../PhotoFrame";
import { ScreenLayout } from "../ScreenLayout";
import { colors } from "../theme";
import { Button } from "../ui/Button";

interface Props {
  photo: Photo;
  refine?: RefineContext;
  onSubmit: () => void;
  onReplace: () => void;
  onRemove: () => void;
}

/** The tourist checks the photo; nothing is sent before the explicit tap. */
export function PreviewView({ photo, refine, onSubmit, onReplace, onRemove }: Props) {
  const { t } = useTranslation("vpr");
  const submitLabel = refine ? t("preview.refineAction") : t("preview.identify");

  return (
    <ScreenLayout actions={<Button label={submitLabel} icon={ScanSearch} onPress={onSubmit} />}>
      {refine ? <RefineBanner refine={refine} /> : null}
      <PhotoFrame photo={photo} label={t("preview.photoLabel")} />
      <View className="flex-row gap-3">
        <PhotoAction
          icon={RefreshCw}
          label={t("preview.replaceShort")}
          accessibilityLabel={t("preview.replace")}
          onPress={onReplace}
        />
        <PhotoAction
          icon={Trash2}
          label={t("preview.removeShort")}
          accessibilityLabel={t("preview.remove")}
          onPress={onRemove}
        />
      </View>
    </ScreenLayout>
  );
}

function RefineBanner({ refine }: { refine: RefineContext }) {
  const { t } = useTranslation("vpr");
  const merges = Boolean(refine.partial.refinementToken);

  return (
    <View className="flex-row items-center gap-3 rounded-2xl border border-orange-100 bg-white p-3">
      <Image
        source={{ uri: refine.firstPhoto.uri }}
        style={{ width: 52, height: 52, borderRadius: 12, backgroundColor: colors.placeholder }}
        contentFit="cover"
        accessibilityLabel={t("preview.firstPhoto")}
      />
      <View className="flex-1 gap-0.5">
        <Text className="text-xs font-semibold uppercase tracking-wide text-primary">
          {t("preview.firstPhoto")} + {t("preview.secondPhoto")}
        </Text>
        <Text className="text-sm leading-5 text-muted">
          {merges ? t("preview.refineHint") : t("preview.refineHintIndependent")}
        </Text>
      </View>
    </View>
  );
}

interface PhotoActionProps {
  icon: LucideIcon;
  label: string;
  accessibilityLabel: string;
  onPress: () => void;
}

function PhotoAction({ icon: Icon, label, accessibilityLabel, onPress }: PhotoActionProps) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      className="min-h-[44px] flex-1 flex-row items-center justify-center gap-2 rounded-xl border border-orange-100 bg-white px-3 active:bg-orange-50"
    >
      <Icon size={18} color={colors.dark} />
      <Text className="text-sm font-semibold text-dark">{label}</Text>
    </Pressable>
  );
}

import { Image } from "expo-image";
import { X } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { Linking, Modal, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { ReferenceImage } from "../types";
import type { ViewerImage } from "./PhotoComparison";
import { IconButton } from "./ui/IconButton";

interface Props {
  image: ViewerImage | null;
  onClose: () => void;
}

/** Full-screen view of one photo, to compare details. */
export function ImageViewer({ image, onClose }: Props) {
  const { t } = useTranslation("vpr");

  return (
    <Modal visible={Boolean(image)} animationType="fade" onRequestClose={onClose} statusBarTranslucent>
      <SafeAreaView className="flex-1 bg-black">
        <View className="flex-row items-center justify-between px-4 py-2">
          <Text className="flex-1 pr-3 text-base font-semibold text-white">{image?.label}</Text>
          <IconButton icon={X} variant="overlay" label={t("common.close")} onPress={onClose} />
        </View>
        {image ? (
          <Image
            source={{ uri: image.uri }}
            style={styles.image}
            contentFit="contain"
            accessibilityLabel={image.label}
          />
        ) : null}
        {image?.credit ? <LicenceCredit image={image.credit} /> : null}
      </SafeAreaView>
    </Modal>
  );
}

/** Credit required by the image licence: discreet, only in the enlarged view. */
function LicenceCredit({ image }: { image: ReferenceImage }) {
  const { t } = useTranslation("vpr");
  const { license, pageUrl } = image;
  if (!license && !pageUrl) return null;

  return (
    <Text className="mx-4 mb-3 text-xs leading-4 text-white/70">
      {license ? t("credit.license", { license }) : null}
      {license && pageUrl ? " · " : null}
      {pageUrl ? (
        <Text accessibilityRole="link" onPress={() => void Linking.openURL(pageUrl)} className="underline">
          {t("credit.details")}
        </Text>
      ) : null}
    </Text>
  );
}

const styles = StyleSheet.create({
  image: { flex: 1 },
});

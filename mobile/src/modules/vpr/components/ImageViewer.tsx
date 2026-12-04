import { Image } from "expo-image";
import { X } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { Modal, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { ImageCredit } from "./ImageCredit";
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
        {image?.reference ? (
          <View className="mx-4 mb-2 rounded-xl bg-white/90 p-3">
            <ImageCredit image={image.reference} />
          </View>
        ) : null}
      </SafeAreaView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  image: { flex: 1 },
});

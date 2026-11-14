
import { View, Text, Pressable } from "react-native";

export default function PhotoScannerSection() {
  return (
    <View className="mb-12 gap-4">
      <Text className="text-xs text-primary">
        PHOTO MAGIC SCANNER
      </Text>

      <Text className="text-2xl font-bold text-dark">
        Spotted a spot on Instagram or TikTok?
        Doroob takes you there.
      </Text>

      <Text className="text-muted">
        Saved a video or reel without knowing
        the exact location? Our scanner identifies
        the exact alley in seconds.
      </Text>

      <View className="rounded-2xl bg-white p-5">
        <Text className="mb-4 font-bold text-dark">
          📍 Matched in 0.8s
        </Text>

        <Text className="text-base font-semibold">
          Riad Yima & Hassan Hajjaj Gallery
        </Text>

        <Text className="mt-2 text-sm text-muted">
          Darb Ajar, Medina — Hidden pop-art tea
          salon and photography gallery.
        </Text>

        <Pressable className="mt-5 items-center rounded-xl border border-dashed border-primary p-6">
          <Text className="font-semibold text-primary">
            📷 Drop or select any screenshot
          </Text>
        </Pressable>
      </View>
    </View>
  );
}

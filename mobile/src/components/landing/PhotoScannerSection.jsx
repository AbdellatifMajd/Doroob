import { View, Text, TouchableOpacity } from "react-native";
import { useTranslation } from "react-i18next";
import { CloudUpload, ScanSearch } from "lucide-react-native";
import { useRouter } from "expo-router";
import { handOffPhoto, PhotoSourceSheet, usePhotoSource } from "../../modules/vpr";

export default function PhotoScannerSection() {
  const { t } = useTranslation();
  const router = useRouter();

  // Same sheet as the scanner; the scan starts there, after the tourist's tap.
  const source = usePhotoSource({
    onPicked: (photo) => {
      handOffPhoto(photo);
      router.navigate("/scanner");
    },
  });

  return (
    <View className="mb-12 gap-5">
      <View className="gap-2">
        <View className="flex-row items-center gap-2">
          <ScanSearch size={24} color="#9a5b2b" />
          <Text className="flex-1 text-xl font-bold text-gray-900">
            {t("photoScanner.sectionTitle")}
          </Text>
        </View>
        <Text className="text-sm leading-6 text-gray-500">
          {t("photoScanner.sectionDescription")}
        </Text>
      </View>

      <TouchableOpacity
        onPress={source.open}
        accessibilityRole="button"
        accessibilityLabel={t("photoScanner.choosePhoto")}
        className="min-h-40 items-center justify-center gap-3 rounded-xl border-2 border-dashed border-gray-300 bg-gray-50 p-5"
      >
        <CloudUpload size={28} color="gray" />
        <Text className="text-center text-sm text-gray-500">
          {t("photoScanner.choosePhoto")}
        </Text>
      </TouchableOpacity>

      <PhotoSourceSheet {...source.sheetProps} />
    </View>
  );
}

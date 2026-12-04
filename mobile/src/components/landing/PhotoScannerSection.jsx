import { Image, View, Text, TouchableOpacity } from "react-native";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import * as ImagePicker from "expo-image-picker";
import {
  CloudUpload,
  X,
  MapPin,
  ScanSearch,
  ArrowRight,
  LockKeyhole,
} from "lucide-react-native";
import { useRouter } from "expo-router";
import { useSelector } from "react-redux";

export default function PhotoScannerSection() {
  const [images, setImages] = useState([]);
  const { t } = useTranslation();
  const router = useRouter();

  const pickImage = async () => {
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ["images"],
      allowsMultipleSelection: true,
      quality: 0.8,
    });

    if (!result.canceled) setImages(result.assets);
  };
  const { isAuthenticated } = useSelector((state) => state.auth);
  const handleScan = () => {
    const uris = JSON.stringify(images.map((i) => i.uri));

    if (isAuthenticated) {
      router.push({ pathname: "/scanner", params: { images: uris } });
      return;
    }

    router.push({
      pathname: "/auth/LoginPage",
      params: { redirect: "/scanner", images: uris },
    });
  };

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
        onPress={pickImage}
        className="min-h-40 items-center justify-center gap-3 rounded-xl border-2 border-dashed border-gray-300 bg-gray-50 p-5"
      >
        <CloudUpload size={28} color="gray" />
        <Text className="text-center text-sm text-gray-500">
          {t(
            images.length
              ? "photoScanner.changePhoto"
              : "photoScanner.choosePhoto",
          )}
        </Text>
      </TouchableOpacity>

      {images.length > 0 && (
        <View className="gap-4">
          <View className="flex-row flex-wrap gap-3">
            {images.map((image) => (
              <View key={image.uri} className="relative h-28 w-28">
                <Image
                  source={{ uri: image.uri }}
                  className="h-full w-full rounded-xl"
                />
                <TouchableOpacity
                  onPress={() =>
                    setImages(images.filter((img) => img.uri !== image.uri))
                  }
                  className="absolute -right-2 -top-2 h-7 w-7 items-center justify-center rounded-full bg-[#9a5b2b]"
                >
                  <X size={16} color="white" />
                </TouchableOpacity>
              </View>
            ))}
          </View>

          <View className="gap-4 rounded-xl border border-gray-200 bg-white p-4">
            <View className="flex-row items-start gap-3">
              <View className="rounded-lg bg-orange-50 p-3">
                <MapPin size={22} color="#9a5b2b" />
              </View>
              <View className="flex-1 gap-1">
                <Text className="text-base font-semibold text-gray-900">
                  {t("photoScanner.readyTitle")}
                </Text>
                <Text className="text-sm leading-5 text-gray-500">
                  {t("photoScanner.readyDescription")}
                </Text>
              </View>
            </View>

            <TouchableOpacity
              onPress={handleScan}
              className="flex-row items-center justify-center gap-3 rounded-xl bg-[#9a5b2b] px-5 py-4"
            >
              <ScanSearch size={20} color="white" />
              <Text className="text-base font-semibold text-white">
                {t("photoScanner.discoverButton")}
              </Text>
              <ArrowRight size={18} color="white" />
            </TouchableOpacity>

            <View className="flex-row items-center justify-center gap-2">
              <LockKeyhole size={13} color="#9CA3AF" />
              <Text className="text-xs text-gray-400">
                {t("photoScanner.signInRequired")}
              </Text>
            </View>
          </View>
        </View>
      )}
    </View>
  );
}

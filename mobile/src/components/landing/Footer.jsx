import { View, Text, Image } from "react-native";
import PrimaryButton from "../ui/PrimaryButton";

export default function Footer() {
  return (
    <View className="items-center gap-4 bg-dark px-6 py-10">
      <Image
        source={require("../../../assets/images/logo4.webp")}
        style={{ width: 120, height: 70 }}
        resizeMode="contain"
      />

      <Text className="text-center text-white">
        Discover Marrakech, your way.
      </Text>

      <Text className="text-center font-semibold text-white">
        Ready to explore Marrakech scam-free?
      </Text>

      <View className="w-full max-w-md">
        <PrimaryButton title="Start my journey now →" />
      </View>

      <Text className="mt-5 text-xs text-white">
        Explore · Map · Photo Scanner · Contact
      </Text>

      <Text className="text-xs text-orange-200">
        © 2026 Doroob. All rights reserved.
      </Text>
    </View>
  );
}

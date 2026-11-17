import { View, Text } from "react-native";
import PrimaryButton from "../ui/PrimaryButton";
import { useTranslation } from "react-i18next";
import { useRouter } from "expo-router";

export default function HeroSection() {
  const {t} = useTranslation();
  const router = useRouter();
  const handlePlanTrip = () => {
    router.push("/auth/LoginPage")
  }

  return (
    <View className="gap-4 py-10">

      <Text className="text-4xl font-bold text-black">
        {t("hero.title")}
        <Text className="text-primary"> {t("hero.titleHighlight")}</Text>
      </Text>

      <Text className="text-base leading-6 text-muted">
        {t("hero.description")}
      </Text>

      <PrimaryButton title={t("hero.planTrip")} onPress={handlePlanTrip}/>
      
    </View>
  );
}

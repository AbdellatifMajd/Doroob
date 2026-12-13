import { View, Text } from "react-native";
import PrimaryButton from "../ui/PrimaryButton";
import { useTranslation } from "react-i18next";
import { useRouter } from "expo-router";
import { useSelector } from "react-redux";
import { QUESTIONNAIRE_ROUTE } from "../../pages/auth/afterAuth";

export default function HeroSection() {
  const {t} = useTranslation();
  const router = useRouter();
  const isAuthenticated = useSelector((state) => state.auth.isAuthenticated);

  // Connecté : questionnaire directement ; sinon connexion, puis retour au questionnaire
  const handlePlanTrip = () => {
    if (isAuthenticated) {
      router.push(QUESTIONNAIRE_ROUTE);
    } else {
      router.push({ pathname: "/auth/LoginPage", params: { redirect: QUESTIONNAIRE_ROUTE } });
    }
  };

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

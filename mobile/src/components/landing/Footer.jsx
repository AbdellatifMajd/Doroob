import { View, Text, Image } from "react-native";
import { useTranslation } from "react-i18next";
import PrimaryButton from "../ui/PrimaryButton";
import { useRouter } from "expo-router";
import { useSelector } from "react-redux";
import { QUESTIONNAIRE_ROUTE } from "../../pages/auth/afterAuth";

export default function Footer() {
  const { t } = useTranslation();
  const router = useRouter()
  const isAuthenticated = useSelector((state) => state.auth.isAuthenticated);

  // Connecté : questionnaire directement ; sinon connexion, puis retour au questionnaire
  const handleStart = () => {
    if (isAuthenticated) {
      router.push(QUESTIONNAIRE_ROUTE);
    } else {
      router.push({ pathname: "/auth/LoginPage", params: { redirect: QUESTIONNAIRE_ROUTE } });
    }
  };

  return (
    <View className="items-center gap-4 bg-dark px-6 py-10">
      <Image
        source={require("../../../assets/images/logo4.webp")}
        style={{ width: 120, height: 70 }}
        resizeMode="contain"
      />

      <Text className="text-center text-white">
        {t("footer.tagline")}
      </Text>

      <Text className="text-center font-semibold text-white">
        {t("footer.heading")}
      </Text>

      <View className="w-full max-w-md">
        <PrimaryButton title={t("footer.button")} onPress={handleStart}/>
      </View>

      <Text className="mt-5 text-xs text-white">
        {t("footer.navigation")}
      </Text>

      <Text className="text-xs text-orange-200">
        {t("footer.copyright")}
      </Text>
    </View>
  );
}
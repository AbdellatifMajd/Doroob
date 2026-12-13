import { router } from "expo-router";
import { Search } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { Pressable, Text } from "react-native";

/** Barre de recherche de l'accueil : ouvre l'onglet Recherche. */
export default function HomeSearchBar() {
  const { t } = useTranslation();

  return (
    <Pressable
      onPress={() => router.navigate("/search")}
      accessibilityRole="search"
      className="mt-4 flex-row items-center rounded-full border border-gray-200 bg-white px-4 h-[50px] active:opacity-80"
    >
      <Search size={18} color="#4b2e1e" />
      <Text className="ml-3 text-[14px] text-[#9CA3AF]">{t("tabs.searchPlaceholder")}</Text>
    </Pressable>
  );
}

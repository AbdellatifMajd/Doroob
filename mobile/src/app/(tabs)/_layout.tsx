import { Tabs } from "expo-router/js-tabs";
import { House, ScanSearch, Search, Star } from "lucide-react-native";
import { useTranslation } from "react-i18next";

const BRAND = "#9A5B2B";
const MUTED = "#7D5A4A";

/** Bottom navigation. Each tab keeps its URL: /LandingPage, /search, /recommendations and /scanner. */
export default function TabsLayout() {
  const { t } = useTranslation();

  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: BRAND,
        tabBarInactiveTintColor: MUTED,
        tabBarStyle: { backgroundColor: "#FFFFFF", borderTopColor: "#F3E6DC" },
        tabBarLabelStyle: { fontWeight: "600" },
      }}
    >
      <Tabs.Screen
        name="LandingPage"
        options={{
          title: t("tabs.home"),
          tabBarIcon: ({ color, size }) => <House color={color} size={size} />,
        }}
      />
      <Tabs.Screen
        name="search"
        options={{
          title: t("tabs.search"),
          tabBarIcon: ({ color, size }) => <Search color={color} size={size} />,
        }}
      />
      <Tabs.Screen
        name="recommendations"
        options={{
          title: t("tabs.recommendations"),
          tabBarIcon: ({ color, size }) => <Star color={color} size={size} />,
        }}
      />
      <Tabs.Screen
        name="scanner"
        options={{
          title: t("tabs.scanner"),
          tabBarIcon: ({ color, size }) => <ScanSearch color={color} size={size} />,
        }}
      />
    </Tabs>
  );
}

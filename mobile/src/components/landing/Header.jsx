import { useState } from "react";
import { useTranslation } from "react-i18next";
import { View, Text, Pressable, Image, Platform, useWindowDimensions } from "react-native";

const languages = [
  { code: "en", flag: "🇬🇧", label: "English" },
  { code: "fr", flag: "🇫🇷", label: "Français" },
  { code: "es", flag: "🇪🇸", label: "Español" },
  { code: "it", flag: "🇮🇹", label: "Italiano" },
];

export default function Header() {
  const [open, setOpen] = useState(false);
  const { t, i18n } = useTranslation();

const { width } = useWindowDimensions();
const isMobile = width < 768;

  const current =
    languages.find((lang) => lang.code === i18n.language) ?? languages[0];

  return (
    <View className="pt-5 flex-row items-center justify-between border-b border-orange-100 bg-white px-3 py-2 md:px-8 md:py-4">
      <Image
        source={require("../../../assets/images/logo1.webp")}
        style={{
          width: isMobile ? 80 : 130,
          height: isMobile ? 48 : 84,
        }}
        resizeMode="contain"
      />

      <View className="flex-row items-center gap-2 md:gap-4">
        <View
          className="relative"
          {...(Platform.OS === "web" && {
            onMouseEnter: () => setOpen(true),
            onMouseLeave: () => setOpen(false),
          })}
        >
          <Pressable
            onPress={() => setOpen(!open)}
            className="flex-row items-center gap-1 rounded-lg border border-orange-100 px-2 py-1 md:px-3"
          >
            <Text className="text-base">{current.flag}</Text>
          </Pressable>

          {open && (
            <View
              className="absolute right-0 top-full z-50 min-w-36 rounded-xl border border-orange-100 bg-white p-2"
              style={{ elevation: 5 }}
            >
              {languages.map((item) => (
                <Pressable
                  key={item.code}
                  onPress={() => {
                    i18n.changeLanguage(item.code);
                    setOpen(false);
                  }}
                  className="flex-row items-center gap-2 rounded-lg px-3 py-2 hover:bg-orange-50"
                >
                  <Text>{item.flag}</Text>
                  <Text className="text-sm text-dark">{item.label}</Text>
                </Pressable>
              ))}
            </View>
          )}
        </View>

        <Pressable className="max-w-36 items-center justify-center rounded-full bg-primary px-3 py-2 md:max-w-none md:px-5 md:py-2">
          <Text
            numberOfLines={2}
            className="text-center text-xs font-semibold text-white md:text-sm"
          >
            {t("tryFree")}
          </Text>
        </Pressable>
      </View>
    </View>
  );
}

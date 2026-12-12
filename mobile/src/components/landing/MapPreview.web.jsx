// Version web de MapPreview.
// react-native-maps ne fonctionne pas dans le navigateur : sur le web, Expo charge
// automatiquement ce fichier à la place de MapPreview.jsx (inchangé sur Android/iOS).
// On affiche les mêmes lieux, sans la carte.
import { View, Text, FlatList, Image, useWindowDimensions } from "react-native";
import { useTranslation } from "react-i18next";
import { marrakechPlaces } from "../../utils";

export default function MapPreview() {
  const { t } = useTranslation();
  const { width } = useWindowDimensions();

  const places = marrakechPlaces;
  const cardWidth = Math.min(width * 0.72, 300);

  if (!places.length) return null;

  return (
    <View className="mb-10 gap-4">
      {/* Header */}
      <View className="gap-1">
        <Text className="text-xl font-bold text-dark">
          {t("mapPreview.exploreTitle")}
        </Text>
      </View>

      {/* Places carousel */}
      <View className="flex-row items-center justify-between">
        <Text className="text-base font-bold text-dark">
          {t("mapPreview.popularPlaces")}
        </Text>
        <Text className="text-xs text-gray-400">
          {places.length} {t("mapPreview.placesCount")}
        </Text>
      </View>

      <FlatList
        data={places}
        horizontal
        showsHorizontalScrollIndicator={false}
        keyExtractor={(item) => String(item.id)}
        contentContainerStyle={{ paddingHorizontal: 2 }}
        ItemSeparatorComponent={() => <View style={{ width: 12 }} />}
        renderItem={({ item }) => (
          <View
            style={{ width: cardWidth }}
            className="overflow-hidden rounded-xl border border-gray-200 bg-white"
          >
            <Image
              source={typeof item.image === "string" ? { uri: item.image } : item.image}
              className="h-36 w-full"
              resizeMode="cover"
            />

            <View className="gap-1 p-3">
              <Text className="font-bold text-dark">
                {t(`places.${item.translationKey}.name`)}
              </Text>
              <Text numberOfLines={2} className="text-xs text-gray-500">
                {t(`places.${item.translationKey}.description`)}
              </Text>
            </View>
          </View>
        )}
      />
    </View>
  );
}

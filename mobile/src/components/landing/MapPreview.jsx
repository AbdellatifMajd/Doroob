
import { useRef, useState } from "react";
import { View, Text, Pressable, FlatList, Image, useWindowDimensions } from "react-native";
import MapView, { Marker } from "react-native-maps";
import { MapPin, Compass, MapPinned, Landmark, Map } from "lucide-react-native";
import { useTranslation } from "react-i18next";
import { marrakechPlaces } from "../../utils";

export default function MapPreview() {
  const { t } = useTranslation();
  const { width } = useWindowDimensions();
  const mapRef = useRef(null);
  const listRef = useRef(null);
  const [selected, setSelected] = useState(0);

  const places = marrakechPlaces;
  const cardWidth = Math.min(width * 0.72, 300);
  const step = cardWidth + 12;

  const selectPlace = (index, scroll = true) => {
    const place = places[index];
    if (!place) return;

    setSelected(index);
    mapRef.current?.animateToRegion({
      latitude: place.latitude,
      longitude: place.longitude,
      latitudeDelta: 0.012,
      longitudeDelta: 0.012,
    }, 600);

    if (scroll) {
      listRef.current?.scrollToIndex({ index, animated: true });
    }
  };

  if (!places.length) return null;

  return (
    <View className="mb-10 gap-4">
      {/* Header */}
      <View className="gap-1">
        <View className="flex-row items-center gap-2">
          <Text className="text-xl font-bold text-dark">
            {t("mapPreview.exploreTitle")}
          </Text>
        </View>
        <Text className="text-sm text-gray-500">
          {t("mapPreview.exploreDescription")}
        </Text>
      </View>

      {/* Map frame */}
      <View className="overflow-hidden rounded-2xl border border-gray-200 bg-white p-2">
        <View className="h-80 overflow-hidden rounded-xl">
          <MapView
            ref={mapRef}
            style={{ flex: 1 }}
            initialRegion={{
              latitude: 31.6305,
              longitude: -7.993,
              latitudeDelta: 0.043,
              longitudeDelta: 0.043,
            }}
            showsCompass={false}
            showsPointsOfInterest={false}
            toolbarEnabled={false}
            moveOnMarkerPress={false}
          >
            {places.map((place, index) => (
              <Marker
                key={place.id}
                coordinate={{
                  latitude: place.latitude,
                  longitude: place.longitude,
                }}
                onPress={() => selectPlace(index)}
              >
                <View
                  style={{
                    backgroundColor: selected === index ? "#9a5b2b" : "white",
                    borderColor: "#9a5b2b",
                    borderWidth: 2,
                    borderRadius: 50,
                    padding: selected === index ? 10 : 7,
                  }}
                >
                  <MapPin
                    size={18}
                    color={selected === index ? "white" : "#9a5b2b"}
                  />
                </View>
              </Marker>
            ))}
          </MapView>
        </View>
      </View>

      {/* Places carousel */}
      <View className="flex-row items-center justify-between">
        <Text className="text-base font-bold text-dark">
          {t("mapPreview.popularPlaces")}
        </Text>
        <Text className="text-xs text-gray-400">
          {selected + 1} / {places.length}
        </Text>
      </View>

      <FlatList
        ref={listRef}
        data={places}
        horizontal
        showsHorizontalScrollIndicator={false}
        keyExtractor={(item) => String(item.id)}
        snapToInterval={step}
        decelerationRate="fast"
        contentContainerStyle={{ paddingHorizontal: 2 }}
        ItemSeparatorComponent={() => <View style={{ width: 12 }} />}
        getItemLayout={(_, index) => ({
          length: step,
          offset: step * index,
          index,
        })}
        onMomentumScrollEnd={(e) =>
          selectPlace(
            Math.min(
              Math.round(e.nativeEvent.contentOffset.x / step),
              places.length - 1
            ),
            false
          )
        }
        renderItem={({ item, index }) => (
          <Pressable
            onPress={() => selectPlace(index)}
            style={{ width: cardWidth }}
            className={`overflow-hidden rounded-xl border bg-white ${
              selected === index ? "border-[#9a5b2b]" : "border-gray-200"
            }`}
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
          </Pressable>
        )}
      />
    </View>
  );
}

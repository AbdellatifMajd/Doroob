import { useRef, useState } from "react";
import {
  View,
  Text,
  Pressable,
  ScrollView,
  Animated,
  Image,
} from "react-native";
import MapView, { Marker } from "react-native-maps";
import { useTranslation } from "react-i18next";
import marrakechPlaces from "../../utils/marrakechPlaces";

export default function MapPreview() {
  const { t } = useTranslation();

  const places = marrakechPlaces;

  const mapRef = useRef(null);

  // First selected place
  const [selectedPlace, setSelectedPlace] = useState(places[0]);

  // Animations
  const fadeAnim = useRef(new Animated.Value(1)).current;
  const slideAnim = useRef(new Animated.Value(0)).current;

  const selectPlace = (place) => {
    if (selectedPlace.id === place.id) return;

    // Update selected place
    setSelectedPlace(place);

    // Smooth map animation
    mapRef.current?.animateToRegion(
      {
        latitude: place.latitude,
        longitude: place.longitude,
        latitudeDelta: 0.012,
        longitudeDelta: 0.012,
      },
      650,
    );

    // Stop previous animations
    fadeAnim.stopAnimation();
    slideAnim.stopAnimation();

    // Reset animation values
    fadeAnim.setValue(0);
    slideAnim.setValue(12);

    // Animate place details
    Animated.parallel([
      Animated.timing(fadeAnim, {
        toValue: 1,
        duration: 350,
        useNativeDriver: true,
      }),

      Animated.spring(slideAnim, {
        toValue: 0,
        friction: 8,
        tension: 65,
        useNativeDriver: true,
      }),
    ]).start();
  };

  return (
    <View className="mb-10 gap-4">
      {/* Section title */}
      <Text className="text-xs font-bold text-primary">
        {t("mapPreview.title", {
          defaultValue: "INTERACTIVE GEMS MAP",
        })}
      </Text>

      <View className="overflow-hidden rounded-2xl bg-white">
        {/* Header */}
        <View className="px-4 pb-3 pt-4">
          <Text className="text-lg font-bold text-dark">
            📍 {t("mapPreview.location")}
          </Text>
        </View>

        {/* Interactive map */}
        <View className="h-72 overflow-hidden">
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
            {places.map((place) => {
              const active = selectedPlace.id === place.id;

              return (
                <Marker
                  key={place.id}
                  coordinate={{
                    latitude: place.latitude,
                    longitude: place.longitude,
                  }}
                  onPress={() => selectPlace(place)}
                  tracksViewChanges={true}
                >
                  <View
                    style={{
                      width: active ? 44 : 34,
                      height: active ? 44 : 34,
                      borderRadius: 24,
                      backgroundColor: active ? "#C75B39" : "#FFFFFF",
                      borderWidth: 2,
                      borderColor: "#C75B39",
                      alignItems: "center",
                      justifyContent: "center",
                    }}
                  >
                    <Text
                      style={{
                        color: active ? "#FFFFFF" : "#C75B39",
                        fontWeight: "bold",
                      }}
                    >
                      {place.id}
                    </Text>
                  </View>
                </Marker>
              );
            })}
          </MapView>
        </View>

        {/* Horizontal places selector */}
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={{
            padding: 16,
            gap: 8,
          }}
        >
          {places.map((place) => {
            const active = selectedPlace.id === place.id;

            return (
              <Pressable
                key={place.id}
                onPress={() => selectPlace(place)}
                className={
                  active
                    ? "rounded-full bg-primary px-4 py-3"
                    : "rounded-full border border-orange-200 bg-white px-4 py-3"
                }
              >
                <Text
                  className={
                    active
                      ? "text-xs font-semibold text-white"
                      : "text-xs text-dark"
                  }
                >
                  {place.id}. {t(`places.${place.translationKey}.name`)}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>

        {/* Animated place details */}
        <Animated.View
          style={{
            opacity: fadeAnim,
            transform: [{ translateY: slideAnim }],
          }}
          className="mx-4 mb-4 overflow-hidden rounded-2xl bg-background"
        >
          <View className="h-36 w-full overflow-hidden rounded-t-2xl">
            <Image
              source={
                typeof selectedPlace.image === "string"
                  ? { uri: selectedPlace.image }
                  : selectedPlace.image
              }
              style={{
                width: "100%",
                height: "100%",
              }}
              resizeMode="cover"
            />
          </View>

          {/* Place description */}
          <View className="gap-2 p-4">
            <Text className="text-base font-bold text-dark">
              📍 {t(`places.${selectedPlace.translationKey}.name`)}
            </Text>

            <Text className="text-sm leading-5 text-muted">
              {t(`places.${selectedPlace.translationKey}.description`)}
            </Text>
          </View>
        </Animated.View>
      </View>
    </View>
  );
}

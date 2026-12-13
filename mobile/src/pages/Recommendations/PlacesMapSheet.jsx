import React, { useMemo, useState } from "react";
import { View, Text, TouchableOpacity, Image, Modal, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import * as Location from "expo-location";

import PlaceMap from "../../components/landing/PlaceMap/PlaceMap";
import PlaceDetailsSheet from "./PlaceDetailsSheet";
import { SourcesLink } from "./Credits";
import { categoryOf, zoneOf } from "./placeLabels";

const BROWN = "#4b2e1e";
const MIN_DELTA = 0.02;

/** Région qui englobe tous les lieux, avec une marge. */
function regionFor(places) {
  const lats = places.map((place) => place.lat);
  const lons = places.map((place) => place.lon);
  const [minLat, maxLat, minLon, maxLon] = [Math.min(...lats), Math.max(...lats), Math.min(...lons), Math.max(...lons)];
  return {
    latitude: (minLat + maxLat) / 2,
    longitude: (minLon + maxLon) / 2,
    latitudeDelta: Math.max((maxLat - minLat) * 1.4, MIN_DELTA),
    longitudeDelta: Math.max((maxLon - minLon) * 1.4, MIN_DELTA),
  };
}

/** Carte plein écran des lieux recommandés d'un onglet (Visit, Eat ou Stay). */
export default function PlacesMapSheet({ visible, title, places, onClose }) {
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose}>
      {visible && places.length > 0 ? <PlacesMap title={title} places={places} onClose={onClose} /> : null}
    </Modal>
  );
}

function PlacesMap({ title, places, onClose }) {
  const [selected, setSelected] = useState(0);
  const [detailsPlace, setDetailsPlace] = useState(null);
  const [permission, requestPermission] = Location.useForegroundPermissions();
  const isNative = Platform.OS !== "web";

  const markers = useMemo(
    () => places.map((place) => ({ id: place.id, latitude: place.lat, longitude: place.lon })),
    [places]
  );
  const initialRegion = useMemo(() => regionFor(places), [places]);
  const place = places[selected];
  const category = categoryOf(place);

  return (
    <SafeAreaView className="flex-1 bg-background">
      <View className="flex-row items-center px-5 py-3">
        <View className="flex-1">
          <Text className="text-base font-bold text-[#4b2e1e]">{title}</Text>
          <Text className="text-[11px] text-gray-500">{places.length} places · tap a pin</Text>
        </View>
        <TouchableOpacity
          onPress={onClose}
          className="w-9 h-9 rounded-full bg-[#EFE7DD] items-center justify-center"
          accessibilityLabel="Close"
        >
          <Ionicons name="close" size={20} color={BROWN} />
        </TouchableOpacity>
      </View>

      <View className="flex-1 overflow-hidden">
        <PlaceMap
          places={markers}
          selected={selected}
          onSelect={setSelected}
          initialRegion={initialRegion}
          showsUserLocation={isNative && Boolean(permission?.granted)}
        />

        {isNative && !permission?.granted && permission?.canAskAgain !== false ? (
          <TouchableOpacity
            onPress={requestPermission}
            className="absolute top-3 right-3 flex-row items-center bg-white rounded-full px-3 py-2 border border-gray-200"
          >
            <Ionicons name="locate-outline" size={15} color={BROWN} />
            <Text className="text-[11px] font-semibold text-[#4b2e1e] ml-1">Show my location</Text>
          </TouchableOpacity>
        ) : null}
      </View>

      <TouchableOpacity
        activeOpacity={0.85}
        onPress={() => setDetailsPlace(place)}
        className="flex-row items-center bg-white border-t border-gray-200 px-5 py-4"
      >
        {place.photo?.thumb_url ? (
          <Image source={{ uri: place.photo.thumb_url }} className="w-16 h-16 rounded-xl bg-[#EFE7DD]" />
        ) : (
          <View className="w-16 h-16 rounded-xl bg-[#EFE7DD] items-center justify-center">
            <Ionicons name={category.icon} size={24} color="#A67A5A" />
          </View>
        )}
        <View className="flex-1 ml-3">
          <Text className="text-[15px] font-bold text-[#4b2e1e]" numberOfLines={1}>
            {place.name}
          </Text>
          <Text className="text-xs text-gray-500 mt-0.5" numberOfLines={1}>
            {category.label} • {zoneOf(place)} • {place.distance_km} km
          </Text>
          <Text className="text-xs font-semibold text-[#4b2e1e] mt-1">See details</Text>
        </View>
        <Ionicons name="chevron-forward" size={20} color={BROWN} />
      </TouchableOpacity>
      <View className="bg-white pb-2">
        <SourcesLink />
      </View>

      {/* Rendue dans la carte : iOS ne présente pas deux modales côte à côte */}
      <PlaceDetailsSheet place={detailsPlace} onClose={() => setDetailsPlace(null)} />
    </SafeAreaView>
  );
}

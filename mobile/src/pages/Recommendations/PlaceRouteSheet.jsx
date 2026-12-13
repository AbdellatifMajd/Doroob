import React, { useEffect, useRef, useState } from "react";
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Linking,
  Modal,
  Platform,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import * as Location from "expo-location";

import PlaceMap from "../../components/landing/PlaceMap/PlaceMap";
import { fetchWalkingRoute } from "../../services/recommendationApi";
import { SourcesLink } from "./Credits";
import RouteLine from "./RouteLine";
import { OSM_ATTRIBUTION } from "./placeLabels";

const BROWN = "#4b2e1e";
const PLACE_DELTA = 0.008;
// Point de départ de secours (pas de localisation, ou utilisateur loin de Marrakech)
const JEMAA_EL_FNA = { latitude: 31.6258, longitude: -7.9891, label: "Jemaa el-Fna" };

function formatDistance(meters) {
  return meters < 1000 ? `${meters} m` : `${(meters / 1000).toFixed(1)} km`;
}

function formatDuration(seconds) {
  const minutes = Math.max(1, Math.round(seconds / 60));
  if (minutes < 60) return `${minutes} min`;
  return `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")}`;
}

/**
 * Carte d'un lieu avec itinéraire à pied tracé DANS l'application (calculé par le service,
 * GET /route). autoStart : calcule l'itinéraire dès l'ouverture (bouton « Directions »).
 */
export default function PlaceRouteSheet({ place, autoStart = false, onClose }) {
  return (
    <Modal visible={Boolean(place)} animationType="slide" onRequestClose={onClose}>
      {place ? <PlaceRoute place={place} autoStart={autoStart} onClose={onClose} /> : null}
    </Modal>
  );
}

function PlaceRoute({ place, autoStart, onClose }) {
  const mapRef = useRef(null);
  const [permission, requestPermission] = Location.useForegroundPermissions();
  const [route, setRoute] = useState(null);
  const [origin, setOrigin] = useState(null);
  const [status, setStatus] = useState("idle"); // idle | locating | routing | done | error
  const [error, setError] = useState(null);
  const isNative = Platform.OS !== "web";
  const destination = { latitude: place.lat, longitude: place.lon };

  const computeRoute = async (from) => {
    setStatus("routing");
    setError(null);
    setOrigin(from);
    try {
      const result = await fetchWalkingRoute(from, destination);
      setRoute(result);
      setStatus("done");
      // Cadre la carte sur tout le trajet
      const points = result.coordinates.map(([latitude, longitude]) => ({ latitude, longitude }));
      mapRef.current?.fitToCoordinates?.(points, {
        edgePadding: { top: 60, right: 40, bottom: 60, left: 40 },
        animated: true,
      });
    } catch (e) {
      console.warn("Walking route unavailable:", e);
      setRoute(null);
      setStatus("error");
      setError({
        message: e.status ? e.message : "Could not reach the recommendation service.",
        tooFar: e.status === 422,
      });
    }
  };

  const routeFromMyPosition = async () => {
    setStatus("locating");
    setError(null);
    try {
      let granted = permission?.granted;
      if (!granted) granted = (await requestPermission()).granted;
      if (!granted) {
        setStatus("error");
        setError({ message: "Location access is off.", noPermission: true });
        return;
      }
      const position = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
      await computeRoute({
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
        label: "Your position",
      });
    } catch (e) {
      console.warn("Position unavailable:", e);
      setStatus("error");
      setError({ message: "We couldn't find your position." });
    }
  };

  useEffect(() => {
    if (autoStart) routeFromMyPosition();
    // Uniquement à l'ouverture
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const busy = status === "locating" || status === "routing";

  return (
    <SafeAreaView className="flex-1 bg-background">
      <View className="flex-row items-center px-5 py-3">
        <View className="flex-1">
          <Text className="text-base font-bold text-[#4b2e1e]" numberOfLines={1}>
            {place.name}
          </Text>
          {route ? (
            <Text className="text-[11px] text-gray-500">From {origin?.label} · on foot</Text>
          ) : null}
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
          ref={mapRef}
          places={[{ id: place.id, ...destination }]}
          selected={0}
          onSelect={() => undefined}
          initialRegion={{ ...destination, latitudeDelta: PLACE_DELTA, longitudeDelta: PLACE_DELTA }}
          showsUserLocation={isNative && Boolean(permission?.granted)}
        >
          {route ? <RouteLine coordinates={route.coordinates} /> : null}
        </PlaceMap>
      </View>

      <View className="bg-white border-t border-gray-200 px-5 pt-4 pb-3">
        {status === "done" && route ? (
          <RouteSummary route={route} onClear={() => { setRoute(null); setStatus("idle"); }} />
        ) : busy ? (
          <View className="flex-row items-center justify-center py-4">
            <ActivityIndicator color={BROWN} />
            <Text className="text-sm text-gray-500 ml-3">
              {status === "locating" ? "Finding your position..." : "Computing the walking route..."}
            </Text>
          </View>
        ) : (
          <>
            {error ? (
              <View className="flex-row items-start mb-3">
                <Ionicons name="alert-circle-outline" size={18} color="#b45309" />
                <Text className="text-[13px] text-amber-700 ml-2 flex-1">{error.message}</Text>
              </View>
            ) : null}

            <TouchableOpacity
              onPress={error?.noPermission ? () => Linking.openSettings() : routeFromMyPosition}
              className="flex-row items-center justify-center rounded-full bg-[#4b2e1e] py-3.5"
            >
              <Ionicons name={error?.noPermission ? "settings-outline" : "walk-outline"} size={18} color="#FFFFFF" />
              <Text className="text-white font-bold ml-2">
                {error?.noPermission ? "Allow location" : error ? "Try again" : "Directions from my position"}
              </Text>
            </TouchableOpacity>

            {/* Pratique hors de Marrakech (préparation du voyage) ou sans localisation */}
            <TouchableOpacity onPress={() => computeRoute(JEMAA_EL_FNA)} className="items-center py-3">
              <Text className="text-[13px] font-semibold text-[#6D3C28]">
                {error?.tooFar ? "Show the route from Jemaa el-Fna instead" : "Start from Jemaa el-Fna"}
              </Text>
            </TouchableOpacity>
          </>
        )}

        <SourcesLink text={route ? `${route.attribution}.` : `Place data ${OSM_ATTRIBUTION}.`} />

      </View>
    </SafeAreaView>
  );
}

function RouteSummary({ route, onClear }) {
  const [showSteps, setShowSteps] = useState(false);

  return (
    <View>
      <View className="flex-row items-center">
        <Ionicons name="walk" size={24} color={BROWN} />
        <View className="flex-1 ml-3">
          <Text className="text-lg font-extrabold text-[#4b2e1e]">{formatDuration(route.duration_s)}</Text>
          <Text className="text-xs text-gray-500">{formatDistance(route.distance_m)} walk</Text>
        </View>
        <TouchableOpacity onPress={onClear} className="px-3 py-2" accessibilityLabel="Clear the route">
          <Text className="text-xs font-semibold text-gray-500">Clear</Text>
        </TouchableOpacity>
      </View>

      <TouchableOpacity
        onPress={() => setShowSteps(!showSteps)}
        className="flex-row items-center justify-between mt-3 py-2 border-t border-gray-100"
      >
        <Text className="text-[13px] font-semibold text-[#4b2e1e]">
          {route.steps.length} steps
        </Text>
        <Ionicons name={showSteps ? "chevron-down" : "chevron-up"} size={16} color={BROWN} />
      </TouchableOpacity>

      {showSteps ? (
        <ScrollView style={{ maxHeight: 220 }} showsVerticalScrollIndicator={false}>
          {route.steps.map((step, i) => (
            <View key={i} className="flex-row items-start py-2 border-t border-gray-100">
              <Text className="w-6 text-xs font-bold text-[#8b5a42]">{i + 1}</Text>
              <Text className="flex-1 text-[13px] text-gray-700">{step.instruction}</Text>
              {step.distance_m > 0 ? (
                <Text className="text-xs text-gray-400 ml-2">{formatDistance(step.distance_m)}</Text>
              ) : null}
            </View>
          ))}
        </ScrollView>
      ) : null}
    </View>
  );
}

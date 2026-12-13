import React, { useEffect, useState } from "react";
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  Image,
  ActivityIndicator,
  Linking,
  Modal,
  useWindowDimensions,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useTranslation } from "react-i18next";
import { Ionicons } from "@expo/vector-icons";

import PlaceMap from "../../components/landing/PlaceMap/PlaceMap";
import { fetchPlaceDetails } from "../../services/recommendationApi";
import { PhotoCreditButton, SourcesLink } from "./Credits";
import PlaceRouteSheet from "./PlaceRouteSheet";
import { categoryOf, zoneOf } from "./placeLabels";

const BROWN = "#4b2e1e";
const MINI_MAP_DELTA = 0.006;

/**
 * Fiche d'un lieu recommandé, en plein écran (glisser vers le bas pour fermer sur iOS).
 * Affiche tout de suite ce que la carte connaît déjà, puis complète avec GET /places/{id} :
 * galerie, résumé Wikipedia, infos pratiques OpenStreetMap.
 */
export default function PlaceDetailsSheet({ place, onClose }) {
  return (
    <Modal
      visible={Boolean(place)}
      animationType="slide"
      presentationStyle="pageSheet"
      onRequestClose={onClose}
    >
      {place ? <PlaceDetails place={place} onClose={onClose} /> : null}
    </Modal>
  );
}

function PlaceDetails({ place, onClose }) {
  const { i18n } = useTranslation();
  const [details, setDetails] = useState(null);
  const [error, setError] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [reloadKey, setReloadKey] = useState(0);
  // null | "map" (carte seule) | "directions" (itinéraire calculé dès l'ouverture)
  const [mapMode, setMapMode] = useState(null);
  const [showFullArticle, setShowFullArticle] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setIsLoading(true);
    setError(false);

    fetchPlaceDetails(place.id, i18n.language)
      .then((result) => {
        if (!cancelled) setDetails(result);
      })
      .catch((e) => {
        console.warn("Place details unavailable:", e);
        if (!cancelled) setError(true);
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [place.id, i18n.language, reloadKey]);

  const data = details || place;
  const category = categoryOf(data);
  const gallery = details?.gallery?.length ? details.gallery : place.photo ? [place.photo] : [];
  const info = details?.info;
  const facts = details?.facts;
  const about = details?.wikipedia?.extract || facts?.description || info?.description;
  const articleSections = details?.wikipedia?.sections || [];

  return (
    <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom", "left", "right"]}>
      <View className="flex-row items-center px-5 py-3 border-b border-gray-100">
        <Text className="flex-1 text-base font-bold text-[#4b2e1e]" numberOfLines={1}>
          {data.name}
        </Text>
        <TouchableOpacity
          onPress={onClose}
          className="w-9 h-9 rounded-full bg-[#EFE7DD] items-center justify-center"
          accessibilityLabel="Close"
        >
          <Ionicons name="close" size={20} color={BROWN} />
        </TouchableOpacity>
      </View>

      <ScrollView contentContainerClassName="pb-10" showsVerticalScrollIndicator={false}>
        <Gallery photos={gallery} categoryIcon={category.icon} />

        <View className="px-5 pt-4">
          <Text className="text-[22px] font-extrabold text-[#4b2e1e]">{data.name}</Text>
          {data.local_name && data.local_name !== data.name ? (
            <Text className="text-sm text-gray-500 mt-0.5">{data.local_name}</Text>
          ) : null}

          {/* Un lieu ouvert depuis l'accueil n'a ces champs qu'une fois la fiche chargée */}
          {data.category ? (
            <View className="flex-row items-center flex-wrap mt-2">
              <Ionicons name={category.icon} size={14} color="#8b5a42" />
              <Text className="text-xs text-[#8b5a42] ml-1">{category.label}</Text>
              <Text className="text-xs text-gray-400 mx-1.5">•</Text>
              <Text className="text-xs text-gray-500">{zoneOf(data)}</Text>
              {data.distance_km >= 0.1 ? (
                <>
                  <Text className="text-xs text-gray-400 mx-1.5">•</Text>
                  <Text className="text-xs text-gray-500">{data.distance_km} km from Jemaa el-Fna</Text>
                </>
              ) : null}
            </View>
          ) : null}

          {(place.penalties || []).map((penalty) => (
            <View key={penalty.rule} className="flex-row items-center mt-2">
              <Ionicons name="alert-circle-outline" size={14} color="#b45309" />
              <Text className="text-xs text-amber-700 ml-1">{penalty.reason}</Text>
            </View>
          ))}

          {isLoading ? (
            <View className="flex-row items-center mt-5">
              <ActivityIndicator size="small" color={BROWN} />
              <Text className="text-xs text-gray-500 ml-2">Loading history, photos and details...</Text>
            </View>
          ) : null}

          {error ? (
            <View className="flex-row items-center mt-5">
              <Ionicons name="cloud-offline-outline" size={16} color="#A67A5A" />
              <Text className="text-xs text-gray-500 ml-2 flex-1">Couldn't load more details.</Text>
              <TouchableOpacity onPress={() => setReloadKey((key) => key + 1)}>
                <Text className="text-xs font-bold text-[#4b2e1e] underline">Try again</Text>
              </TouchableOpacity>
            </View>
          ) : null}

          {about || articleSections.length > 0 ? (
            <Section title="About">
              {about ? <Text className="text-sm text-gray-700 leading-[22px]">{about}</Text> : null}

              {showFullArticle
                ? articleSections.map((section, i) => (
                    <View key={`${i}-${section.title}`} className="mt-4">
                      <Text
                        className={
                          section.level <= 2
                            ? "text-[15px] font-bold text-[#4b2e1e] mb-1"
                            : "text-[13px] font-semibold text-[#6D3C28] mb-1"
                        }
                      >
                        {section.title}
                      </Text>
                      <Text className="text-sm text-gray-700 leading-[22px]">{section.text}</Text>
                    </View>
                  ))
                : null}

              {articleSections.length > 0 ? (
                <TouchableOpacity
                  onPress={() => setShowFullArticle(!showFullArticle)}
                  className="flex-row items-center self-start mt-3 rounded-full bg-[#EFE7DD] px-4 py-2"
                >
                  <Text className="text-[13px] font-bold text-[#4b2e1e] mr-1">
                    {showFullArticle ? "Show less" : "Discover more"}
                  </Text>
                  <Ionicons name={showFullArticle ? "chevron-up" : "chevron-down"} size={15} color={BROWN} />
                </TouchableOpacity>
              ) : null}

              {!showFullArticle && articleSections.length > 0 ? (
                <Text className="text-[11px] text-gray-400 mt-2">
                  {articleSections
                    .filter((section) => section.level <= 2)
                    .map((section) => section.title)
                    .slice(0, 5)
                    .join(" · ")}
                </Text>
              ) : null}
            </Section>
          ) : null}

          <Guide guide={details?.guide} />

          <PracticalInfo info={info} />

          <Section title="Location">
            <TouchableOpacity
              activeOpacity={0.85}
              onPress={() => setMapMode("map")}
              className="h-44 rounded-2xl overflow-hidden border border-gray-200"
              accessibilityLabel="Open the map"
            >
              {/* Carte non interactive : un appui ouvre la carte plein écran */}
              <View pointerEvents="none" className="flex-1">
                <PlaceMap
                  places={[{ id: data.id, latitude: data.lat, longitude: data.lon }]}
                  selected={0}
                  onSelect={() => undefined}
                  initialRegion={{
                    latitude: data.lat,
                    longitude: data.lon,
                    latitudeDelta: MINI_MAP_DELTA,
                    longitudeDelta: MINI_MAP_DELTA,
                  }}
                />
              </View>
            </TouchableOpacity>

            <View className="flex-row mt-3 gap-3">
              <TouchableOpacity
                onPress={() => setMapMode("map")}
                className="flex-1 flex-row items-center justify-center rounded-full border border-[#4b2e1e] py-3"
              >
                <Ionicons name="map-outline" size={16} color={BROWN} />
                <Text className="text-[13px] font-bold text-[#4b2e1e] ml-1.5">Open map</Text>
              </TouchableOpacity>
              <TouchableOpacity
                onPress={() => setMapMode("directions")}
                className="flex-1 flex-row items-center justify-center rounded-full bg-[#4b2e1e] py-3"
              >
                <Ionicons name="walk-outline" size={16} color="#FFFFFF" />
                <Text className="text-[13px] font-bold text-white ml-1.5">Directions</Text>
              </TouchableOpacity>
            </View>
          </Section>

          {__DEV__ && details?.details_note ? (
            <Text className="text-[11px] text-gray-400 text-center mt-5">{details.details_note}</Text>
          ) : null}

          <SourcesLink text={details?.attribution} className="mt-5" />
        </View>
      </ScrollView>

      {/* Rendue dans la fiche : iOS ne présente pas deux modales côte à côte */}
      <PlaceRouteSheet
        place={mapMode ? data : null}
        autoStart={mapMode === "directions"}
        onClose={() => setMapMode(null)}
      />
    </SafeAreaView>
  );
}

function Gallery({ photos, categoryIcon }) {
  const { width } = useWindowDimensions();
  const [index, setIndex] = useState(0);
  const [failed, setFailed] = useState({});
  const height = Math.round(width * 0.62);

  const visible = photos.filter((photo) => photo?.thumb_url && !failed[photo.url]);

  if (visible.length === 0) {
    return (
      <View style={{ height: height * 0.7 }} className="w-full bg-[#EFE7DD] items-center justify-center">
        <Ionicons name={categoryIcon} size={44} color="#A67A5A" />
        <Text className="text-[11px] text-[#A67A5A] mt-2">No photo available</Text>
      </View>
    );
  }

  const current = visible[Math.min(index, visible.length - 1)];

  return (
    <View>
      <ScrollView
        horizontal
        pagingEnabled
        showsHorizontalScrollIndicator={false}
        onMomentumScrollEnd={(e) => setIndex(Math.round(e.nativeEvent.contentOffset.x / width))}
      >
        {visible.map((photo) => (
          <Image
            key={photo.url}
            source={{ uri: photo.thumb_url }}
            style={{ width, height }}
            className="bg-[#EFE7DD]"
            resizeMode="cover"
            onError={() => setFailed((all) => ({ ...all, [photo.url]: true }))}
          />
        ))}
      </ScrollView>

      {visible.length > 1 ? (
        <View className="absolute top-3 right-3 bg-black/50 rounded-full px-2 py-1">
          <Text className="text-[10px] text-white">
            {Math.min(index, visible.length - 1) + 1} / {visible.length}
          </Text>
        </View>
      ) : null}

      <PhotoCreditButton photo={current} style={{ bottom: 12, right: 12 }} />
    </View>
  );
}

/** Fiche du guide Wikivoyage : conseils, prix, horaires, accès. */
function Guide({ guide }) {
  if (!guide) return null;

  const rows = [
    guide.price && { icon: "pricetag-outline", label: "Price", value: guide.price },
    guide.hours && { icon: "time-outline", label: "Hours", value: guide.hours },
    guide.directions && { icon: "navigate-outline", label: "Getting there", value: guide.directions },
    guide.address && { icon: "location-outline", label: "Address", value: guide.address },
  ].filter(Boolean);

  return (
    <Section title="Travel guide">
      <View className="bg-[#FBF6EF] rounded-2xl border border-[#EFE3D8] px-4 py-3">
        {guide.text ? <Text className="text-sm text-gray-700 leading-[22px]">{guide.text}</Text> : null}

        {rows.map((row, i) => (
          <View key={row.label} className={`flex-row ${guide.text || i > 0 ? "mt-3" : ""}`}>
            <Ionicons name={row.icon} size={16} color="#8b5a42" style={{ marginTop: 2 }} />
            <View className="ml-3 flex-1">
              <Text className="text-[11px] text-gray-400">{row.label}</Text>
              <Text className="text-[13px] text-[#4b2e1e]">{row.value}</Text>
            </View>
          </View>
        ))}
      </View>
    </Section>
  );
}

function PracticalInfo({ info }) {
  if (!info) return null;

  const rows = [
    info.opening_hours && { icon: "time-outline", label: "Opening hours", value: info.opening_hours },
    info.phone && {
      icon: "call-outline",
      label: "Phone",
      value: info.phone,
      onPress: () => Linking.openURL(`tel:${info.phone.split(";")[0].replace(/\s+/g, "")}`),
    },
    info.website && {
      icon: "globe-outline",
      label: "Website",
      value: info.website.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, ""),
      onPress: () => Linking.openURL(info.website),
    },
    info.cuisine?.length > 0 && { icon: "restaurant-outline", label: "Cuisine", value: info.cuisine.join(", ") },
    info.stars && { icon: "star-outline", label: "Rating", value: "★".repeat(Math.min(info.stars, 7)) },
    info.rooms && { icon: "bed-outline", label: "Rooms", value: String(info.rooms) },
    info.fee !== null && info.fee !== undefined && {
      icon: "ticket-outline",
      label: "Entrance",
      value: info.fee ? "Paid entry" : "Free entry",
    },
    info.halal && { icon: "checkmark-circle-outline", label: "Halal", value: "Halal food" },
  ].filter(Boolean);

  if (rows.length === 0) return null;

  return (
    <Section title="Practical info">
      <View className="bg-white rounded-2xl border border-gray-200">
        {rows.map((row, i) => (
          <TouchableOpacity
            key={row.label}
            disabled={!row.onPress}
            onPress={row.onPress}
            className={`flex-row items-center px-4 py-3 ${i > 0 ? "border-t border-gray-100" : ""}`}
          >
            <Ionicons name={row.icon} size={17} color="#8b5a42" />
            <View className="ml-3 flex-1">
              <Text className="text-[11px] text-gray-400">{row.label}</Text>
              <Text className={`text-[13px] text-[#4b2e1e] ${row.onPress ? "underline" : ""}`}>
                {row.value}
              </Text>
            </View>
          </TouchableOpacity>
        ))}
      </View>
    </Section>
  );
}

function Section({ title, children }) {
  return (
    <View className="mt-6">
      <Text className="text-xs font-bold tracking-[0.6px] uppercase text-[#4b3621] mb-2">{title}</Text>
      {children}
    </View>
  );
}

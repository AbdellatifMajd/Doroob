import React, { useEffect, useRef, useState } from "react";
import {
  View,
  Text,
  TextInput,
  ScrollView,
  TouchableOpacity,
  Image,
  ActivityIndicator,
  Keyboard,
  Linking,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";

import { getRecommendationServiceUrl, searchPlaces } from "../../services/recommendationApi";
import { PhotoCreditButton, SourcesLink } from "../Recommendations/Credits";
import PlaceDetailsSheet from "../Recommendations/PlaceDetailsSheet";
import { categoryOf, zoneOf } from "../Recommendations/placeLabels";

const MIN_QUERY_LENGTH = 2;
const DEBOUNCE_MS = 350;

// Recherches proposées avant de taper
const SUGGESTIONS = [
  { label: "Monuments", query: "monument", icon: "business-outline" },
  { label: "Gardens", query: "garden", icon: "leaf-outline" },
  { label: "Museums", query: "museum", icon: "library-outline" },
  { label: "Souks", query: "souk", icon: "basket-outline" },
  { label: "Restaurants", query: "restaurant", icon: "restaurant-outline" },
  { label: "Riads", query: "riad", icon: "home-outline" },
];

const POPULAR = ["Koutoubia", "Majorelle", "Bahia Palace", "Jemaa el-Fna", "Ourika"];

function Thumbnail({ place }) {
  const [failed, setFailed] = useState(false);
  const category = categoryOf(place);

  if (!place.photo?.thumb_url || failed) {
    return (
      <View className="w-16 h-16 rounded-xl bg-[#EFE7DD] items-center justify-center">
        <Ionicons name={category.icon} size={24} color="#A67A5A" />
      </View>
    );
  }
  return (
    <Image
      source={{ uri: place.photo.thumb_url }}
      className="w-16 h-16 rounded-xl bg-[#EFE7DD]"
      resizeMode="cover"
      onError={() => setFailed(true)}
    />
  );
}

function ResultRow({ place, onOpen }) {
  const category = categoryOf(place);

  return (
    <TouchableOpacity
      activeOpacity={0.85}
      onPress={onOpen}
      className="flex-row items-center bg-white rounded-2xl border border-gray-200 p-2.5 mb-3"
      accessibilityHint="Shows photos, history and practical information"
    >
      <Thumbnail place={place} />

      <View className="flex-1 mx-3">
        <Text className="text-[15px] font-bold text-[#4b2e1e]" numberOfLines={1}>
          {place.name}
        </Text>
        <View className="flex-row items-center flex-wrap mt-1">
          <Ionicons name={category.icon} size={12} color="#8b5a42" />
          <Text className="text-xs text-[#8b5a42] ml-1">{category.label}</Text>
          <Text className="text-xs text-gray-400 mx-1.5">•</Text>
          <Text className="text-xs text-gray-500">{zoneOf(place)}</Text>
        </View>
        <Text className="text-[11px] text-gray-400 mt-0.5">{place.distance_km} km from Jemaa el-Fna</Text>
      </View>

      <Ionicons name="chevron-forward" size={18} color="#8b5a42" />
    </TouchableOpacity>
  );
}

function CommonsPhoto({ photo, onOpenPlace }) {
  const [failed, setFailed] = useState(false);
  if (failed || !photo.thumb_url) return null;

  const open = () => (photo.place_id ? onOpenPlace(photo) : Linking.openURL(photo.page_url));

  return (
    <TouchableOpacity activeOpacity={0.85} onPress={open} className="w-40 mr-3">
      <View>
        <Image
          source={{ uri: photo.thumb_url }}
          className="w-40 h-28 rounded-xl bg-[#EFE7DD]"
          resizeMode="cover"
          onError={() => setFailed(true)}
        />
        <PhotoCreditButton photo={photo} />
      </View>
      <Text className="text-[11px] text-[#4b2e1e] font-semibold mt-1.5" numberOfLines={1}>
        {photo.place_name || photo.title}
      </Text>
      <Text className="text-[10px] text-gray-400" numberOfLines={1}>
        {photo.place_name ? "Tap to see the place" : "View on Wikimedia Commons"}
      </Text>
    </TouchableOpacity>
  );
}

function Chip({ label, icon, onPress }) {
  return (
    <TouchableOpacity
      onPress={onPress}
      className="flex-row items-center bg-white border border-gray-200 rounded-full px-3.5 py-2 mr-2 mb-2"
    >
      {icon ? <Ionicons name={icon} size={14} color="#4b2e1e" /> : null}
      <Text className={`text-xs font-semibold text-[#4b2e1e] ${icon ? "ml-1.5" : ""}`}>{label}</Text>
    </TouchableOpacity>
  );
}

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const [selectedPlace, setSelectedPlace] = useState(null);
  const inputRef = useRef(null);

  const trimmed = query.trim();
  const isActive = trimmed.length >= MIN_QUERY_LENGTH;

  const changeQuery = (text) => {
    setQuery(text);
    setError("");
    if (text.trim().length >= MIN_QUERY_LENGTH) {
      setIsLoading(true);
    } else {
      setIsLoading(false);
      setData(null);
    }
  };

  // Recherche lancée 350 ms après la dernière frappe ; la précédente est annulée.
  useEffect(() => {
    if (trimmed.length < MIN_QUERY_LENGTH) return undefined;

    const controller = new AbortController();
    const timer = setTimeout(() => {
      searchPlaces(trimmed, { signal: controller.signal })
        .then((result) => {
          setData(result);
          setIsLoading(false);
        })
        .catch((e) => {
          if (e.name === "AbortError") return;
          console.warn("Search unavailable:", e);
          setError(
            `Could not reach the search service (${getRecommendationServiceUrl()}). ` +
              "Make sure it is running, then try again."
          );
          setIsLoading(false);
        });
    }, DEBOUNCE_MS);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [trimmed, reloadKey]);

  const retry = () => {
    setError("");
    setIsLoading(true);
    setReloadKey((key) => key + 1);
  };

  const openCommonsPlace = (photo) => {
    const known = data?.results?.find((place) => place.id === photo.place_id);
    setSelectedPlace(known || { id: photo.place_id, name: photo.place_name, photo });
  };

  const results = data?.results || [];
  const commons = data?.commons_photos || [];

  return (
    <SafeAreaView className="flex-1 bg-background" edges={["top", "left", "right"]}>
      <View className="items-center px-5 pt-4 pb-2">
        <Text className="text-xs font-bold tracking-[0.6px] uppercase text-[#4b3621]">Search</Text>
        <Text className="text-[10px] text-gray-500 mt-0.5">Places and photos in Marrakech</Text>
      </View>

      <View className="px-5 pt-2 pb-3">
        <View className="flex-row items-center bg-white border border-gray-200 rounded-full px-4 h-[50px]">
          <Ionicons name="search" size={18} color="#4b2e1e" />
          <TextInput
            ref={inputRef}
            className="flex-1 h-full ml-2.5 py-0 text-[14px] text-[#4b2e1e]"
            textAlignVertical="center"
            placeholder="Search a place, e.g. Koutoubia, garden..."
            placeholderTextColor="#9CA3AF"
            value={query}
            onChangeText={changeQuery}
            returnKeyType="search"
            autoCorrect={false}
            onSubmitEditing={() => Keyboard.dismiss()}
          />
          {query ? (
            <TouchableOpacity
              onPress={() => {
                changeQuery("");
                inputRef.current?.focus();
              }}
              accessibilityLabel="Clear the search"
            >
              <Ionicons name="close-circle" size={20} color="#9CA3AF" />
            </TouchableOpacity>
          ) : null}
        </View>
      </View>

      <ScrollView
        className="flex-1"
        contentContainerClassName="px-5 pb-[30px]"
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        {!isActive ? (
          <View>
            <Text className="text-[15px] font-semibold text-[#4b2e1e] mb-3">Browse by type</Text>
            <View className="flex-row flex-wrap">
              {SUGGESTIONS.map((item) => (
                <Chip key={item.query} label={item.label} icon={item.icon} onPress={() => changeQuery(item.query)} />
              ))}
            </View>

            <Text className="text-[15px] font-semibold text-[#4b2e1e] mt-5 mb-3">Popular places</Text>
            <View className="flex-row flex-wrap">
              {POPULAR.map((name) => (
                <Chip key={name} label={name} onPress={() => changeQuery(name)} />
              ))}
            </View>

            <Text className="text-xs text-gray-400 text-center leading-[18px] mt-8">
              Search more than 2,000 places: monuments, gardens, restaurants, riads...
              Names work in English, French or Arabic.
            </Text>
          </View>
        ) : isLoading ? (
          <View className="items-center mt-16">
            <ActivityIndicator size="large" color="#4b2e1e" />
            <Text className="text-sm text-gray-500 mt-4">Searching...</Text>
          </View>
        ) : error ? (
          <View className="items-center mt-12 px-4">
            <Ionicons name="cloud-offline-outline" size={40} color="#A67A5A" />
            <Text className="text-sm text-gray-500 text-center mt-3 mb-5">{error}</Text>
            <TouchableOpacity className="bg-[#4b2e1e] rounded-full px-6 py-3" onPress={retry}>
              <Text className="text-white font-bold">Try again</Text>
            </TouchableOpacity>
          </View>
        ) : (
          <View>
            {results.length === 0 && commons.length === 0 ? (
              <View className="items-center mt-12">
                <Ionicons name="search-outline" size={40} color="#A67A5A" />
                <Text className="text-sm text-gray-500 text-center mt-3">
                  No place found for “{trimmed}”.{"\n"}Try another name or a type of place.
                </Text>
              </View>
            ) : null}

            {results.length > 0 ? (
              <View>
                <Text className="text-xs text-gray-500 mb-3">
                  {results.length} place{results.length > 1 ? "s" : ""} found
                </Text>
                {results.map((place) => (
                  <ResultRow key={place.id} place={place} onOpen={() => setSelectedPlace(place)} />
                ))}
              </View>
            ) : null}

            {commons.length > 0 ? (
              <View className="mt-4">
                <View className="flex-row items-center mb-3">
                  <Ionicons name="images-outline" size={16} color="#4b2e1e" />
                  <Text className="text-[15px] font-semibold text-[#4b2e1e] ml-2">
                    Photos from Wikimedia Commons
                  </Text>
                </View>
                <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                  {commons.map((photo) => (
                    <CommonsPhoto key={photo.url} photo={photo} onOpenPlace={openCommonsPlace} />
                  ))}
                </ScrollView>
              </View>
            ) : null}

            {data?.photos_note ? (
              <Text className="text-[11px] text-gray-400 text-center mt-4">{data.photos_note}</Text>
            ) : null}

            {results.length > 0 || commons.length > 0 ? <SourcesLink className="mt-6" /> : null}
          </View>
        )}
      </ScrollView>

      <PlaceDetailsSheet place={selectedPlace} onClose={() => setSelectedPlace(null)} />
    </SafeAreaView>
  );
}

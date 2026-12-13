import React, { useEffect, useState } from "react";
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  Image,
  ActivityIndicator,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useSelector } from "react-redux";
import { Ionicons, MaterialCommunityIcons } from "@expo/vector-icons";

import {
  fetchRecommendations,
  getRecommendationServiceUrl,
} from "../../services/recommendationApi";
import { QUESTIONNAIRE_ROUTE } from "../auth/afterAuth";
import { PhotoCreditButton, SourcesLink } from "./Credits";
import PlaceDetailsSheet from "./PlaceDetailsSheet";
import PlaceRouteSheet from "./PlaceRouteSheet";
import PlacesMapSheet from "./PlacesMapSheet";
import { categoryOf, zoneOf } from "./placeLabels";

const TABS = [
  { kind: "visit", label: "Visit", icon: "camera-outline", mapTitle: "Places to visit" },
  { kind: "eat", label: "Eat", icon: "restaurant-outline", mapTitle: "Where to eat" },
  { kind: "stay", label: "Stay", icon: "bed-outline", mapTitle: "Where to stay" },
];

function PlacePhoto({ place }) {
  const [failed, setFailed] = useState(false);
  const category = categoryOf(place);
  const photo = place.photo;

  if (!photo?.thumb_url || failed) {
    return (
      <View className="h-40 w-full rounded-t-2xl bg-[#EFE7DD] items-center justify-center">
        <Ionicons name={category.icon} size={40} color="#A67A5A" />
        <Text className="text-[11px] text-[#A67A5A] mt-2">No photo available</Text>
      </View>
    );
  }

  return (
    <View>
      <Image
        source={{ uri: photo.thumb_url }}
        className="h-40 w-full rounded-t-2xl bg-[#EFE7DD]"
        resizeMode="cover"
        onError={() => setFailed(true)}
      />
      <PhotoCreditButton photo={photo} />
    </View>
  );
}

function PlaceCard({ place, onOpen, onShowMap, selecting, selected, onToggle }) {
  const category = categoryOf(place);

  return (
    <TouchableOpacity
      activeOpacity={0.9}
      onPress={selecting ? onToggle : onOpen}
      className={`bg-white rounded-2xl mb-4 ${
        selected ? "border-[1.5px] border-[#4b2e1e]" : "border border-gray-200"
      }`}
      accessibilityState={selecting ? { checked: selected } : undefined}
      accessibilityHint={
        selecting ? "Adds this place to your plan" : "Shows photos, history and practical information"
      }
    >
      <View>
        <PlacePhoto place={place} />
        {selecting && (
          <View
            className={`absolute top-3 right-3 w-8 h-8 rounded-full items-center justify-center border-2 border-white ${
              selected ? "bg-[#4b2e1e]" : "bg-black/30"
            }`}
          >
            {selected && <Ionicons name="checkmark" size={18} color="#FFFFFF" />}
          </View>
        )}
      </View>

      <View className="p-4 pt-3">
        <Text className="text-[16px] font-bold text-[#4b2e1e]">{place.name}</Text>

        <View className="flex-row items-center flex-wrap mt-1">
          <Ionicons name={category.icon} size={13} color="#8b5a42" />
          <Text className="text-xs text-[#8b5a42] ml-1">{category.label}</Text>
          <Text className="text-xs text-gray-400 mx-1.5">•</Text>
          <Text className="text-xs text-gray-500">{zoneOf(place)}</Text>
          <Text className="text-xs text-gray-400 mx-1.5">•</Text>
          <Text className="text-xs text-gray-500">{place.distance_km} km away</Text>
        </View>

        {place.includes?.length > 0 && (
          <View className="flex-row items-center mt-1.5">
            <Ionicons name="add-circle-outline" size={13} color="#2e7d32" />
            <Text className="text-xs text-[#2e7d32] ml-1">Includes: {place.includes.join(", ")}</Text>
          </View>
        )}

        {place.penalties.map((penalty) => (
          <View key={penalty.rule} className="flex-row items-center mt-2">
            <Ionicons name="alert-circle-outline" size={14} color="#b45309" />
            <Text className="text-xs text-amber-700 ml-1">{penalty.reason}</Text>
          </View>
        ))}

        <View className="flex-row items-center justify-between mt-3">
          <TouchableOpacity onPress={onShowMap} className="flex-row items-center py-1">
            <MaterialCommunityIcons name="map-marker-outline" size={15} color="#4b2e1e" />
            <Text className="text-xs font-semibold text-[#4b2e1e] ml-1 underline">View on the map</Text>
          </TouchableOpacity>
          {selecting ? (
            <Text className="text-xs font-semibold text-[#8b5a42]">
              {selected ? "Selected" : "Tap to select"}
            </Text>
          ) : (
            <View className="flex-row items-center">
              <Text className="text-xs font-semibold text-[#8b5a42]">Details</Text>
              <Ionicons name="chevron-forward" size={14} color="#8b5a42" />
            </View>
          )}
        </View>
      </View>
    </TouchableOpacity>
  );
}

function HeaderButton({ icon, label, onPress }) {
  return (
    <TouchableOpacity
      className="w-10 h-10 rounded-full border border-gray-200 bg-white justify-center items-center"
      onPress={onPress}
      accessibilityLabel={label}
    >
      <Ionicons name={icon} size={18} color="#4b3621" />
    </TouchableOpacity>
  );
}

function Header({ onNewTrip, onEditPreferences }) {
  return (
    <View className="flex-row items-center px-5 pt-4 pb-2">
      {onNewTrip ? (
        <HeaderButton icon="calendar-outline" label="Change my trip dates" onPress={onNewTrip} />
      ) : (
        <View className="w-10 h-10" />
      )}

      <View className="flex-1 items-center">
        <Text className="text-xs font-bold tracking-[0.6px] uppercase text-[#4b3621]">
          Recommendations
        </Text>
        <Text className="text-[10px] text-gray-500 mt-0.5">Places for you in Marrakech</Text>
      </View>

      {onEditPreferences ? (
        <HeaderButton icon="options-outline" label="Edit my preferences" onPress={onEditPreferences} />
      ) : (
        <View className="w-10 h-10" />
      )}
    </View>
  );
}

function Prompt({ icon, title, text, primary, secondary }) {
  return (
    <View className="flex-1 items-center justify-center px-8">
      <View className="w-20 h-20 rounded-full bg-[#EFE7DD] items-center justify-center mb-5">
        <Ionicons name={icon} size={36} color="#4b2e1e" />
      </View>

      <Text className="text-[22px] font-extrabold text-[#4b2e1e] uppercase text-center leading-7">
        {title}
      </Text>
      <Text className="text-sm text-gray-500 text-center leading-[22px] mt-3 mb-7">{text}</Text>

      <TouchableOpacity
        className="w-full bg-[#4b2e1e] rounded-full py-4 flex-row items-center justify-center"
        onPress={primary.onPress}
      >
        <Text className="text-white font-bold text-base mr-2">{primary.label}</Text>
        <Ionicons name="arrow-forward" size={19} color="#FFFFFF" />
      </TouchableOpacity>

      {secondary && (
        <TouchableOpacity className="mt-4" onPress={secondary.onPress}>
          <Text className="text-[13px] text-[#6D3C28] font-semibold">{secondary.label}</Text>
        </TouchableOpacity>
      )}
    </View>
  );
}

function PlanActions({ onGenerate, onChoose }) {
  return (
    <View className="bg-white rounded-2xl border border-gray-200 p-4 mt-5">
      <Text className="text-[15px] font-bold text-[#4b2e1e]">Your day-by-day plan</Text>
      <Text className="text-xs text-gray-500 leading-[18px] mt-1">
        Get a plan built from your answers, or pick the places you like first: we’ll include them all
        and add the rest.
      </Text>
      <TouchableOpacity
        onPress={onGenerate}
        className="bg-[#4b2e1e] rounded-full py-3 mt-4 flex-row items-center justify-center"
      >
        <Ionicons name="sparkles-outline" size={16} color="#FFFFFF" />
        <Text className="text-white font-bold text-sm ml-2">Generate my plan</Text>
      </TouchableOpacity>
      <TouchableOpacity
        onPress={onChoose}
        className="rounded-full border border-[#4b2e1e] py-3 mt-2.5 flex-row items-center justify-center"
      >
        <Ionicons name="checkbox-outline" size={16} color="#4b2e1e" />
        <Text className="text-[#4b2e1e] font-bold text-sm ml-2">Choose places</Text>
      </TouchableOpacity>
    </View>
  );
}

function SelectionBar({ count, onCancel, onGenerate }) {
  return (
    <View className="flex-row items-center px-5 pt-3 pb-4 bg-white border-t border-gray-200">
      <TouchableOpacity onPress={onCancel} className="py-3 pr-4">
        <Text className="text-sm font-semibold text-[#6D3C28]">Cancel</Text>
      </TouchableOpacity>
      <TouchableOpacity
        onPress={onGenerate}
        disabled={count === 0}
        className={`flex-1 rounded-full py-3.5 flex-row items-center justify-center ${
          count === 0 ? "bg-[#4b2e1e]/40" : "bg-[#4b2e1e]"
        }`}
      >
        <Ionicons name="sparkles-outline" size={16} color="#FFFFFF" />
        <Text className="text-white font-bold text-sm ml-2">Generate my plan ({count})</Text>
      </TouchableOpacity>
    </View>
  );
}

function RecommendationsList({ avoidTags, onGeneratePlan }) {
  const [selecting, setSelecting] = useState(false);
  const [selectedIds, setSelectedIds] = useState([]);
  const [activeKind, setActiveKind] = useState("visit");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [showTips, setShowTips] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const [detailsPlace, setDetailsPlace] = useState(null);
  const [mapPlace, setMapPlace] = useState(null);
  const [showAllOnMap, setShowAllOnMap] = useState(false);

  const tagsKey = avoidTags.join(",");

  useEffect(() => {
    let cancelled = false;

    fetchRecommendations({ avoidTags: tagsKey ? tagsKey.split(",") : [] })
      .then((result) => {
        if (!cancelled) setData(result);
      })
      .catch((e) => {
        console.warn("Recommendations unavailable:", e);
        if (!cancelled) {
          setError(
            `Could not reach the recommendation service (${getRecommendationServiceUrl()}). ` +
              "Make sure it is running, then try again."
          );
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [tagsKey, reloadKey]);

  const toggle = (placeId) =>
    setSelectedIds((ids) => (ids.includes(placeId) ? ids.filter((id) => id !== placeId) : [...ids, placeId]));

  const stopSelecting = () => {
    setSelecting(false);
    setSelectedIds([]);
  };

  const retry = () => {
    setIsLoading(true);
    setError("");
    setReloadKey((key) => key + 1);
  };

  if (isLoading) {
    return (
      <View className="flex-1 items-center justify-center px-10">
        <ActivityIndicator size="large" color="#4b2e1e" />
        <Text className="text-sm text-gray-500 text-center mt-4">
          Finding places that match your preferences...
        </Text>
      </View>
    );
  }

  if (error) {
    return (
      <View className="flex-1 items-center justify-center px-8">
        <Ionicons name="cloud-offline-outline" size={40} color="#A67A5A" />
        <Text className="text-sm text-gray-500 text-center mt-3 mb-5">{error}</Text>
        <TouchableOpacity className="bg-[#4b2e1e] rounded-full px-6 py-3" onPress={retry}>
          <Text className="text-white font-bold">Try again</Text>
        </TouchableOpacity>
      </View>
    );
  }

  const places = data.results?.[activeKind] || [];
  const constraints = data.itinerary_constraints || [];
  const activeTab = TABS.find((tab) => tab.kind === activeKind);

  return (
    <>
      <ScrollView
        className="flex-1"
        contentContainerClassName="px-5 pb-[30px]"
        showsVerticalScrollIndicator={false}
      >
        <Text className="text-[26px] font-extrabold text-[#4b2e1e] uppercase text-center leading-8 mt-2">
          Your places in Marrakech
        </Text>
        <Text className="text-sm text-gray-500 text-center leading-[22px] mt-3">
          {data.stats.excluded > 0
            ? `We set aside ${data.stats.excluded} places that don't match your answers.`
            : "Here are the most popular places in Marrakech."}
        </Text>

        {constraints.length > 0 && (
          <View className="bg-[#e6f4ea] rounded-2xl px-4 py-3 mt-5">
            <TouchableOpacity
              className="flex-row items-center justify-between"
              onPress={() => setShowTips(!showTips)}
            >
              <View className="flex-row items-center">
                <Ionicons name="bulb-outline" size={16} color="#2e7d32" />
                <Text className="text-[#2e7d32] text-xs font-bold ml-2">
                  {constraints.length} tip{constraints.length > 1 ? "s" : ""} for your itinerary
                </Text>
              </View>
              <Ionicons name={showTips ? "chevron-up" : "chevron-down"} size={16} color="#2e7d32" />
            </TouchableOpacity>

            {showTips &&
              constraints.map((item) => (
                <Text key={item.tag} className="text-[#2e7d32] text-xs mt-2">
                  • {item.constraint}
                </Text>
              ))}
          </View>
        )}

        {selecting ? (
          <View className="bg-[#EFE7DD] rounded-2xl px-4 py-3 mt-5 flex-row items-center">
            <Ionicons name="hand-left-outline" size={16} color="#4b2e1e" />
            <Text className="text-xs text-[#4b2e1e] ml-2 flex-1 leading-[18px]">
              Tap the places you like in Visit, Eat and Stay. A hotel you pick becomes your starting
              point each day.
            </Text>
          </View>
        ) : (
          <PlanActions onGenerate={() => onGeneratePlan([])} onChoose={() => setSelecting(true)} />
        )}

        <View className="flex-row bg-white border border-gray-200 rounded-full p-1 mt-5 mb-5">
          {TABS.map((tab) => {
            const isActive = activeKind === tab.kind;
            return (
              <TouchableOpacity
                key={tab.kind}
                onPress={() => setActiveKind(tab.kind)}
                className={`flex-1 flex-row items-center justify-center py-2 rounded-full ${
                  isActive ? "bg-[#4b2e1e]" : ""
                }`}
              >
                <Ionicons name={tab.icon} size={15} color={isActive ? "#FFFFFF" : "#6B7280"} />
                <Text className={`text-xs font-bold ml-1.5 ${isActive ? "text-white" : "text-gray-500"}`}>
                  {tab.label}
                </Text>
              </TouchableOpacity>
            );
          })}
        </View>

        {__DEV__ && data.photos_note && (
          <Text className="text-[11px] text-gray-400 text-center mb-4">{data.photos_note}</Text>
        )}

        {places.length > 0 && (
          <TouchableOpacity
            onPress={() => setShowAllOnMap(true)}
            className="flex-row items-center justify-center rounded-full border border-[#4b2e1e] py-2.5 mb-4"
          >
            <Ionicons name="map-outline" size={16} color="#4b2e1e" />
            <Text className="text-[13px] font-bold text-[#4b2e1e] ml-1.5">
              See all {places.length} on the map
            </Text>
          </TouchableOpacity>
        )}

        {places.length === 0 ? (
          <Text className="text-sm text-gray-500 text-center mt-6">
            No place matches your answers in this category.
          </Text>
        ) : (
          places.map((place) => (
            <PlaceCard
              key={place.id}
              place={place}
              onOpen={() => setDetailsPlace(place)}
              onShowMap={() => setMapPlace(place)}
              selecting={selecting}
              selected={selectedIds.includes(place.id)}
              onToggle={() => toggle(place.id)}
            />
          ))
        )}

        <SourcesLink text={data.attribution} className="mt-2" />
      </ScrollView>

      {selecting && (
        <SelectionBar
          count={selectedIds.length}
          onCancel={stopSelecting}
          onGenerate={() => {
            onGeneratePlan(selectedIds);
            stopSelecting();
          }}
        />
      )}

      <PlaceDetailsSheet place={detailsPlace} onClose={() => setDetailsPlace(null)} />
      <PlaceRouteSheet place={mapPlace} onClose={() => setMapPlace(null)} />
      <PlacesMapSheet
        visible={showAllOnMap}
        title={activeTab.mapTitle}
        places={places}
        onClose={() => setShowAllOnMap(false)}
      />
    </>
  );
}

/**
 * Onglet « Recommendations » :
 *  - pas connecté            → créer un compte (puis questionnaire) ;
 *  - questionnaire non rempli → le remplir ;
 *  - sinon                    → lieux recommandés selon les dernières réponses,
 *                               et génération d'un plan (avec ou sans lieux choisis).
 * Les préférences sont données une fois : ensuite, seules les dates du séjour sont redemandées.
 */
export default function RecommendationsPage() {
  const router = useRouter();
  const { isAuthenticated, sessionChecked } = useSelector((state) => state.auth);
  const { avoidTags, trip } = useSelector((state) => state.preferences);

  const goToQuestionnaire = () => router.push(QUESTIONNAIRE_ROUTE);
  const editPreferences = () =>
    router.push({
      pathname: "/questionnaire/preferences",
      params: trip?.tripId ? { tripId: trip.tripId } : {},
    });
  const generatePlan = (selectedIds) =>
    router.push({ pathname: "/plan", params: selectedIds.length ? { ids: selectedIds.join(",") } : {} });
  const answered = isAuthenticated && avoidTags !== null;

  let content;
  if (!sessionChecked) {
    content = (
      <View className="flex-1 items-center justify-center">
        <ActivityIndicator size="large" color="#4b2e1e" />
      </View>
    );
  } else if (!isAuthenticated) {
    content = (
      <Prompt
        icon="person-add-outline"
        title="Create your account"
        text="Sign up, answer a short questionnaire, and we'll recommend places in Marrakech that suit you."
        primary={{
          label: "Create an account",
          onPress: () =>
            router.push({ pathname: "/auth/SignupPage", params: { redirect: QUESTIONNAIRE_ROUTE } }),
        }}
        secondary={{
          label: "I already have an account",
          onPress: () =>
            router.push({ pathname: "/auth/LoginPage", params: { redirect: QUESTIONNAIRE_ROUTE } }),
        }}
      />
    );
  } else if (!answered) {
    content = (
      <Prompt
        icon="clipboard-outline"
        title="Tell us about your trip"
        text="Answer a few questions about your dates and what you want to avoid. It takes less than a minute."
        primary={{ label: "Start the questionnaire", onPress: goToQuestionnaire }}
      />
    );
  } else {
    content = (
      <RecommendationsList key={avoidTags.join(",")} avoidTags={avoidTags} onGeneratePlan={generatePlan} />
    );
  }

  return (
    <SafeAreaView className="flex-1 bg-background" edges={["top", "left", "right"]}>
      <Header
        onNewTrip={answered ? goToQuestionnaire : null}
        onEditPreferences={answered ? editPreferences : null}
      />
      {content}
    </SafeAreaView>
  );
}

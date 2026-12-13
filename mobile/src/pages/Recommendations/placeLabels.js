// Libellés et icônes partagés par la page, la fiche détaillée et la carte des recommandations.

export const CATEGORIES = {
  attraction: { label: "Attraction", icon: "star-outline" },
  monument: { label: "Monument", icon: "business-outline" },
  museum: { label: "Museum", icon: "library-outline" },
  garden: { label: "Garden", icon: "leaf-outline" },
  nature: { label: "Nature", icon: "trail-sign-outline" },
  viewpoint: { label: "Viewpoint", icon: "eye-outline" },
  souk: { label: "Souk", icon: "basket-outline" },
  shop: { label: "Shop", icon: "bag-handle-outline" },
  hammam_spa: { label: "Hammam & spa", icon: "water-outline" },
  zoo: { label: "Zoo", icon: "paw-outline" },
  thrill_activity: { label: "Activity", icon: "flash-outline" },
  animal_activity: { label: "Animal activity", icon: "paw-outline" },
  restaurant: { label: "Restaurant", icon: "restaurant-outline" },
  cafe: { label: "Café", icon: "cafe-outline" },
  bar: { label: "Bar", icon: "wine-outline" },
  nightclub: { label: "Nightclub", icon: "musical-notes-outline" },
  casino: { label: "Casino", icon: "dice-outline" },
  hotel: { label: "Hotel", icon: "bed-outline" },
  riad: { label: "Riad", icon: "home-outline" },
  guest_house: { label: "Guest house", icon: "home-outline" },
  hostel: { label: "Hostel", icon: "people-outline" },
  camping: { label: "Camping", icon: "bonfire-outline" },
};

export const ZONES = {
  medina: "Medina",
  city: "City",
  desert: "Agafay desert",
  mountains: "Atlas mountains",
  countryside: "Countryside",
};

export function categoryOf(place) {
  return CATEGORIES[place.category] || { label: place.category, icon: "location-outline" };
}

export function zoneOf(place) {
  return ZONES[place.zone] || place.zone;
}

export const OSM_ATTRIBUTION = "© OpenStreetMap contributors";

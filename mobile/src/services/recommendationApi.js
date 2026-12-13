import Constants from "expo-constants";
import { Platform } from "react-native";

// Appel au service de recommandation (microservices/recommendation-service) :
//  - POST /recommendations : tags à éviter (profil du questionnaire) → lieux classés, avec photos ;
//  - POST /plans : plan de séjour jour par jour.

const RECOMMENDATION_SERVICE_PORT = 8002;
// La première recherche de photos (Wikimedia) peut prendre une vingtaine de secondes
const REQUEST_TIMEOUT_MS = 60 * 1000;

/**
 * 1. EXPO_PUBLIC_RECOMMENDATION_API_URL si elle est définie (ex. dans mobile/.env.local) ;
 * 2. sinon, en développement, l'adresse IP du PC qui fait tourner Expo, port 8002 ;
 * 3. sinon localhost (10.0.2.2 depuis l'émulateur Android).
 */
export function getRecommendationServiceUrl() {
  const configured = process.env.EXPO_PUBLIC_RECOMMENDATION_API_URL;
  if (configured) {
    return configured.replace(/\/+$/, "");
  }

  if (Platform.OS !== "web") {
    const devServerHost = Constants.expoConfig?.hostUri?.split(":")[0];
    if (devServerHost) {
      return `http://${devServerHost}:${RECOMMENDATION_SERVICE_PORT}`;
    }
  }

  const localhost = Platform.OS === "android" ? "10.0.2.2" : "localhost";
  return `http://${localhost}:${RECOMMENDATION_SERVICE_PORT}`;
}

/**
 * Fiche détaillée d'un lieu (GET /places/{type}/{id}) : infos pratiques OpenStreetMap,
 * résumé Wikipedia dans la langue de l'application et galerie de photos.
 */
export async function fetchPlaceDetails(placeId, language = "en") {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const lang = encodeURIComponent(String(language).slice(0, 2).toLowerCase());
    const response = await fetch(`${getRecommendationServiceUrl()}/places/${placeId}?lang=${lang}`, {
      headers: { Accept: "application/json" },
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new Error(`The recommendation service responded with status ${response.status}.`);
    }

    return await response.json();
  } finally {
    clearTimeout(timeout);
  }
}

/**
 * Itinéraire à pied calculé par le service (GET /route, OSRM) : distance, durée,
 * tracé [[lat, lon], ...] et étapes. En cas d'échec, l'erreur porte le message du service.
 */
export async function fetchWalkingRoute(from, to) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 30 * 1000);

  try {
    const params = new URLSearchParams({
      from_lat: String(from.latitude),
      from_lon: String(from.longitude),
      to_lat: String(to.latitude),
      to_lon: String(to.longitude),
    });
    const response = await fetch(`${getRecommendationServiceUrl()}/route?${params}`, {
      headers: { Accept: "application/json" },
      signal: controller.signal,
    });
    const body = await response.json().catch(() => ({}));

    if (!response.ok) {
      const error = new Error(
        typeof body.detail === "string" ? body.detail : "Could not compute a walking route."
      );
      error.status = response.status;
      throw error;
    }
    return body;
  } finally {
    clearTimeout(timeout);
  }
}

/**
 * Recherche de lieux (GET /search) : lieux du catalogue + photos Wikimedia Commons.
 * `signal` permet d'annuler une recherche dépassée par une frappe plus récente.
 */
export async function searchPlaces(query, { signal, limit = 20 } = {}) {
  const params = new URLSearchParams({ q: query, limit: String(limit) });
  const response = await fetch(`${getRecommendationServiceUrl()}/search?${params}`, {
    headers: { Accept: "application/json" },
    signal,
  });

  if (!response.ok) {
    throw new Error(`The recommendation service responded with status ${response.status}.`);
  }
  return response.json();
}

export async function fetchRecommendations({ avoidTags, limitPerKind = 15 }) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const response = await fetch(`${getRecommendationServiceUrl()}/recommendations`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({
        avoid_tags: avoidTags,
        kinds: ["visit", "eat", "stay"],
        limit_per_kind: limitPerKind,
        with_photos: true,
      }),
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new Error(`The recommendation service responded with status ${response.status}.`);
    }

    return await response.json();
  } finally {
    clearTimeout(timeout);
  }
}

/**
 * Plan de séjour jour par jour (POST /plans) : tous les lieux choisis (selectedPlaceIds),
 * complétés par des lieux recommandés selon le questionnaire. Sans choix : plan 100 % recommandé.
 */
export async function fetchPlan({ avoidTags, days, startDate = null, selectedPlaceIds = [] }) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const response = await fetch(`${getRecommendationServiceUrl()}/plans`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({
        avoid_tags: avoidTags ?? [],
        days,
        start_date: startDate,
        selected_place_ids: selectedPlaceIds,
        with_photos: true,
      }),
      signal: controller.signal,
    });

    if (!response.ok) {
      const error = new Error(`The recommendation service responded with status ${response.status}.`);
      error.status = response.status;
      throw error;
    }

    return await response.json();
  } finally {
    clearTimeout(timeout);
  }
}

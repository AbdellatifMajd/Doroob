import Constants from "expo-constants";
import { Platform } from "react-native";

// Appels au service FastAPI :
//  - POST /trips          : détails du voyage (dates, voyageurs, budget) → trip_id ;
//  - POST /travel-profile : réponses du questionnaire → profil (restrictions),
//                           enregistré dans le même fichier que le voyage.
//
// Formats échangés :
//  - détails du voyage : { departure_date: "AAAA-MM-JJ", return_date, travelers: { adults, children },
//                          budget: { amount, currency: "EUR" | "MAD" | "USD" } }
//  - préférences       : { trip_id?, answers: { [questionId]: { selected: number[], custom: string[] } } }
//  - profil renvoyé    : { generated_at, raw_answers, restrictions[], tags[], merged_duplicates[] }

const AI_SERVICE_PORT = 8001;
const REQUEST_TIMEOUT_MS = 30 * 1000;

// ---------------------------------------------------------------------
// Adresse du service
// ---------------------------------------------------------------------

/**
 * 1. EXPO_PUBLIC_AI_SERVICE_URL si elle est définie (ex. dans mobile/.env.local) ;
 * 2. sinon, en développement, l'adresse IP du PC qui fait tourner Expo
 *    (fonctionne sur un téléphone du même réseau Wi-Fi) ;
 * 3. sinon localhost (10.0.2.2 depuis l'émulateur Android).
 */
export function getAiServiceUrl() {
  const configured = process.env.EXPO_PUBLIC_AI_SERVICE_URL;
  if (configured) {
    return configured.replace(/\/+$/, "");
  }

  if (Platform.OS !== "web") {
    const devServerHost = Constants.expoConfig?.hostUri?.split(":")[0];
    if (devServerHost) {
      return `http://${devServerHost}:${AI_SERVICE_PORT}`;
    }
  }

  const localhost = Platform.OS === "android" ? "10.0.2.2" : "localhost";
  return `http://${localhost}:${AI_SERVICE_PORT}`;
}

// ---------------------------------------------------------------------
// Requête
// ---------------------------------------------------------------------

/**
 * Sépare, pour chaque question, les ids des options prédéfinies cochées
 * et les textes des réponses personnalisées.
 *
 * `pendingInputs` : texte encore dans le champ « réponse personnalisée »
 * (saisi sans appuyer sur « + ») ; il est envoyé aussi, pour ne pas être perdu.
 */
export function buildTravelPreferencesPayload(
  questions,
  answers,
  customOptions,
  pendingInputs = {},
  tripId
) {
  const payload = {
    answers: {},
  };
  if (tripId) {
    payload.trip_id = tripId;
  }

  questions.forEach((question) => {
    const selectedIds = answers[question.id] || [];
    const predefinedIds = question.options.map((option) => option.id);

    const selected = selectedIds.filter(
      (id) => typeof id === "number" && predefinedIds.includes(id)
    );
    const custom = (customOptions[question.id] || [])
      .filter((option) => selectedIds.includes(option.id))
      .map((option) => option.title.trim())
      .filter((title) => title.length > 0);

    const pending = (pendingInputs[question.id] || "").trim();
    if (pending.length > 0 && !custom.includes(pending)) {
      custom.push(pending);
    }

    if (selected.length > 0 || custom.length > 0) {
      payload.answers[String(question.id)] = { selected, custom };
    }
  });

  return payload;
}

async function postJson(path, body) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const response = await fetch(`${getAiServiceUrl()}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(body),
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new ServiceError(response.status);
    }

    return await response.json();
  } finally {
    clearTimeout(timeout);
  }
}

/** Le service a répondu, mais avec une erreur (ex. 404 : voyage introuvable). */
export class ServiceError extends Error {
  constructor(status) {
    super(`The service responded with status ${status}.`);
    this.status = status;
  }
}

export function createTrip(payload) {
  return postJson("/trips", payload);
}

export function fetchTravelProfile(payload) {
  return postJson("/travel-profile", payload);
}

// ---------------------------------------------------------------------
// Résumé lisible du profil (affiché dans l'alerte)
// ---------------------------------------------------------------------

export function formatTravelProfileSummary(profile) {
  const predefined = profile.restrictions.filter((r) => r.source === "predefined");
  const custom = profile.restrictions.filter((r) => r.source === "custom");
  const lines = [];

  const count = profile.restrictions.length;
  lines.push(`${count} item${count === 1 ? "" : "s"} to avoid.`);

  if (predefined.length > 0) {
    lines.push("", "Your choices:");
    predefined.forEach((r) => lines.push(`• ${r.title}`));
  }

  if (custom.length > 0) {
    lines.push("", "Your own answers:");
    custom.forEach((r) => lines.push(`• ${r.title}`));
  }

  if (profile.tags.length > 0) {
    lines.push("", `Tags (${profile.tags.length}):`, profile.tags.join(", "));
  }

  const duplicateTexts = new Set(profile.merged_duplicates.map((d) => d.original_text));
  if (duplicateTexts.size > 0) {
    lines.push("", `Already covered by your choices: ${duplicateTexts.size} answer(s).`);
  }

  return lines.join("\n");
}

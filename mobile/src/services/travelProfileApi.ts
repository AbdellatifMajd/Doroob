import Constants from "expo-constants";
import { Platform } from "react-native";

// Appels au service FastAPI :
//  - POST /trips          : détails du voyage (dates, voyageurs, budget) → trip_id ;
//  - POST /travel-profile : réponses du questionnaire → profil (restrictions),
//                           enregistré dans le même fichier que le voyage.

const AI_SERVICE_PORT = 8001;
const REQUEST_TIMEOUT_MS = 30 * 1000;

// ---------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------

export type Currency = "EUR" | "MAD" | "USD";

export type TripDetailsPayload = {
  departure_date: string; // AAAA-MM-JJ
  return_date: string;
  travelers: { adults: number; children: number };
  budget: { amount: number; currency: Currency };
};

export type Trip = {
  trip_id: string;
  created_at: string;
  updated_at: string;
  trip_details: Omit<TripDetailsPayload, "budget"> & {
    duration: { days: number; nights: number };
    budget: { amount: number; currency: Currency };
  };
  traveler_profile: TravelProfile | null;
};

export type TravelPreferencesPayload = {
  trip_id?: string;
  answers: Record<string, { selected: number[]; custom: string[] }>;
};

export type Restriction = {
  id: number | string;
  category: number;
  category_label: string;
  title: string;
  description: string | null;
  tags: string[];
  source: "predefined" | "custom";
  matched_option_id: number | null;
  origin_question_id: number;
  original_text: string | null;
};

export type TravelProfile = {
  generated_at: string;
  raw_answers: TravelPreferencesPayload["answers"];
  restrictions: Restriction[];
  tags: string[];
  merged_duplicates: {
    origin_question_id: number;
    original_text: string;
    matched_restriction_id: number | string;
  }[];
};

// ---------------------------------------------------------------------
// Adresse du service
// ---------------------------------------------------------------------

/**
 * 1. EXPO_PUBLIC_AI_SERVICE_URL si elle est définie (ex. dans mobile/.env.local) ;
 * 2. sinon, en développement, l'adresse IP du PC qui fait tourner Expo
 *    (fonctionne sur un téléphone du même réseau Wi-Fi) ;
 * 3. sinon localhost (10.0.2.2 depuis l'émulateur Android).
 */
export function getAiServiceUrl(): string {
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
  questions: { id: number; options: { id: number }[] }[],
  answers: Record<number, (number | string)[]>,
  customOptions: Record<number, { id: string; title: string }[]>,
  pendingInputs: Record<number, string> = {},
  tripId?: string
): TravelPreferencesPayload {
  const payload: TravelPreferencesPayload = {
    answers: {},
  };
  if (tripId) {
    payload.trip_id = tripId;
  }

  questions.forEach((question) => {
    const selectedIds = answers[question.id] || [];
    const predefinedIds = question.options.map((option) => option.id);

    const selected = selectedIds.filter(
      (id): id is number => typeof id === "number" && predefinedIds.includes(id)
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

async function postJson<T>(path: string, body: unknown): Promise<T> {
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

    return (await response.json()) as T;
  } finally {
    clearTimeout(timeout);
  }
}

/** Le service a répondu, mais avec une erreur (ex. 404 : voyage introuvable). */
export class ServiceError extends Error {
  constructor(public status: number) {
    super(`The service responded with status ${status}.`);
  }
}

export function createTrip(payload: TripDetailsPayload): Promise<Trip> {
  return postJson<Trip>("/trips", payload);
}

export function fetchTravelProfile(payload: TravelPreferencesPayload): Promise<TravelProfile> {
  return postJson<TravelProfile>("/travel-profile", payload);
}

// ---------------------------------------------------------------------
// Résumé lisible du profil (affiché dans l'alerte)
// ---------------------------------------------------------------------

export function formatTravelProfileSummary(profile: TravelProfile): string {
  const predefined = profile.restrictions.filter((r) => r.source === "predefined");
  const custom = profile.restrictions.filter((r) => r.source === "custom");
  const lines: string[] = [];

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

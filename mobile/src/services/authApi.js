import AsyncStorage from "@react-native-async-storage/async-storage";
import Constants from "expo-constants";
import { Platform } from "react-native";

// Appels à l'API d'authentification Laravel (backend/, jetons Sanctum) :
//  - POST /api/register : { name, email, password } → { user, token }
//  - POST /api/login    : { email, password }       → { user, token }
//  - GET  /api/user     : (jeton)                   → { user }
//  - POST /api/logout   : (jeton)                   → révoque le jeton

const BACKEND_PORT = 8000;
const REQUEST_TIMEOUT_MS = 15 * 1000;
const SESSION_KEY = "doroob.session";

/**
 * 1. EXPO_PUBLIC_API_URL si elle est définie (ex. dans mobile/.env.local) ;
 * 2. sinon, en développement, l'adresse IP du PC qui fait tourner Expo
 *    (Laravel lancé avec : php artisan serve --host=0.0.0.0) ;
 * 3. sinon localhost (10.0.2.2 depuis l'émulateur Android).
 */
export function getApiUrl() {
  const configured = process.env.EXPO_PUBLIC_API_URL;
  if (configured) {
    return configured.replace(/\/+$/, "");
  }

  if (Platform.OS !== "web") {
    const devServerHost = Constants.expoConfig?.hostUri?.split(":")[0];
    if (devServerHost) {
      return `http://${devServerHost}:${BACKEND_PORT}`;
    }
  }

  const localhost = Platform.OS === "android" ? "10.0.2.2" : "localhost";
  return `http://${localhost}:${BACKEND_PORT}`;
}

/** Erreur à afficher telle quelle à l'utilisateur. */
export class AuthError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function request(path, { method = "GET", body, token } = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  let response;
  try {
    response = await fetch(`${getApiUrl()}/api${path}`, {
      method,
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
  } catch {
    throw new AuthError(
      `Could not reach the server (${getApiUrl()}). Check your connection and try again.`
    );
  } finally {
    clearTimeout(timeout);
  }

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    // Erreurs de validation Laravel : { message, errors: { champ: [messages] } }
    const firstError = data.errors && Object.values(data.errors)[0]?.[0];
    let message = firstError || data.message || "Something went wrong. Please try again.";
    if (response.status === 429) {
      message = "Too many attempts. Please wait a minute and try again.";
    }
    throw new AuthError(message, response.status);
  }

  return data;
}

export function registerUser({ name, email, password }) {
  return request("/register", {
    method: "POST",
    body: { name: name.trim(), email: email.trim(), password, device_name: Platform.OS },
  });
}

export function loginUser({ email, password }) {
  return request("/login", {
    method: "POST",
    body: { email: email.trim(), password, device_name: Platform.OS },
  });
}

export function fetchCurrentUser(token) {
  return request("/user", { token });
}

export function logoutUser(token) {
  return request("/logout", { method: "POST", token });
}

// ---------------------------------------------------------------------
// Session enregistrée sur le téléphone (reste connecté après redémarrage)
// ---------------------------------------------------------------------

export async function saveSession(session) {
  await AsyncStorage.setItem(SESSION_KEY, JSON.stringify(session));
}

export async function loadSession() {
  const raw = await AsyncStorage.getItem(SESSION_KEY);
  return raw ? JSON.parse(raw) : null;
}

export async function clearSession() {
  await AsyncStorage.removeItem(SESSION_KEY);
}

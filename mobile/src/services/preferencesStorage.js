import AsyncStorage from "@react-native-async-storage/async-storage";

// Réponses du questionnaire et dernier séjour, gardés sur le téléphone, une entrée par utilisateur.
const keyFor = (userId) => `doroob.preferences.${userId}`;

/** { avoidTags, trip } ; null pour ce qui n'a pas encore été donné. */
export async function loadPreferences(userId) {
  if (userId == null) return { avoidTags: null, trip: null };
  const raw = await AsyncStorage.getItem(keyFor(userId));
  const saved = raw ? JSON.parse(raw) : {};
  return { avoidTags: saved.avoidTags ?? null, trip: saved.trip ?? null };
}

async function update(userId, changes) {
  if (userId == null) return;
  const current = await loadPreferences(userId);
  await AsyncStorage.setItem(keyFor(userId), JSON.stringify({ ...current, ...changes }));
}

export const savePreferences = (userId, avoidTags) => update(userId, { avoidTags });

export const saveTrip = (userId, trip) => update(userId, { trip });

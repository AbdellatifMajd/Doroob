import AsyncStorage from "@react-native-async-storage/async-storage";

// Réponses du questionnaire gardées sur le téléphone, une entrée par utilisateur.
const keyFor = (userId) => `doroob.preferences.${userId}`;

export async function savePreferences(userId, avoidTags) {
  if (userId == null) return;
  await AsyncStorage.setItem(keyFor(userId), JSON.stringify({ avoidTags }));
}

export async function loadPreferences(userId) {
  if (userId == null) return null;
  const raw = await AsyncStorage.getItem(keyFor(userId));
  return raw ? JSON.parse(raw).avoidTags ?? null : null;
}

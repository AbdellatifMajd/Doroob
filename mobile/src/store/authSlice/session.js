import { login, logout, sessionChecked } from "./index";
import { clearPreferences, restorePreferences as restoreSaved } from "../preferencesSlice";
import { loadPreferences } from "../../services/preferencesStorage";
import {
  clearSession,
  fetchCurrentUser,
  loadSession,
  logoutUser,
  saveSession,
} from "../../services/authApi";

/** Après connexion / inscription : garde la session en mémoire et sur le téléphone. */
export async function startSession(dispatch, { user, token }) {
  dispatch(login({ user, token }));
  await restorePreferences(dispatch, user);
  try {
    await saveSession({ user, token });
  } catch (error) {
    console.warn("Could not save the session:", error);
  }
}

/** Réponses du questionnaire déjà données par cet utilisateur sur ce téléphone. */
async function restorePreferences(dispatch, user) {
  try {
    dispatch(restoreSaved(await loadPreferences(user?.id)));
  } catch {
    dispatch(clearPreferences());
  }
}

/** Au lancement de l'app : reprend la session enregistrée, si le jeton est encore valide. */
export async function restoreSession(dispatch) {
  let session;
  try {
    session = await loadSession();
  } catch {
    session = null;
  }
  if (!session?.token) {
    dispatch(sessionChecked());
    return;
  }

  dispatch(login(session));
  await restorePreferences(dispatch, session.user);
  dispatch(sessionChecked());

  try {
    const { user } = await fetchCurrentUser(session.token);
    dispatch(login({ user, token: session.token }));
    await saveSession({ user, token: session.token });
  } catch (error) {
    // Jeton révoqué ou expiré : on déconnecte. Sans réseau, on garde la session.
    if (error.status === 401) {
      dispatch(logout());
      dispatch(clearPreferences());
      await clearSession();
    }
  }
}

/** Déconnexion : révoque le jeton côté serveur (si possible) et efface la session. */
export async function endSession(dispatch, token) {
  dispatch(logout());
  dispatch(clearPreferences());
  await clearSession().catch(() => {});
  if (token) {
    await logoutUser(token).catch(() => {});
  }
}

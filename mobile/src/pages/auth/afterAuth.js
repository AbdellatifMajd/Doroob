import { router } from "expo-router";

export const QUESTIONNAIRE_ROUTE = "/questionnaire/tripDetails";

// Pages vers lesquelles on peut revenir après connexion / inscription (?redirect=...)
const ALLOWED_REDIRECTS = [QUESTIONNAIRE_ROUTE];

/** Après connexion ou inscription : retour à la page qui l'a demandée, sinon l'accueil. */
export function goAfterAuth(redirect) {
  // Back to the scanner already open below: the selected photo is still there.
  if (redirect === "/scanner") {
    router.dismissTo("/scanner");
    return;
  }

  if (ALLOWED_REDIRECTS.includes(redirect)) {
    router.replace(redirect);
    return;
  }

  router.replace("/LandingPage");
}

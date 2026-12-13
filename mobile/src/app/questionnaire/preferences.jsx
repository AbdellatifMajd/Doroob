import RequireAuth from "../../components/auth/RequireAuth";
import TravelPreferencesPage from "../../pages/Questionnaire/TravelPreferences/TravelPreferencesPage";
import { QUESTIONNAIRE_ROUTE } from "../../pages/auth/afterAuth";

export default function TravelPreferencesScreen() {
  return (
    <RequireAuth redirect={QUESTIONNAIRE_ROUTE}>
      <TravelPreferencesPage />
    </RequireAuth>
  );
}

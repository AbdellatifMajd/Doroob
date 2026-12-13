import RequireAuth from "../../components/auth/RequireAuth";
import TripDetails from "../../pages/Questionnaire/TripDetails/TripDetails";
import { QUESTIONNAIRE_ROUTE } from "../../pages/auth/afterAuth";

export default function TripDetailsScreen() {
  return (
    <RequireAuth redirect={QUESTIONNAIRE_ROUTE}>
      <TripDetails />
    </RequireAuth>
  );
}

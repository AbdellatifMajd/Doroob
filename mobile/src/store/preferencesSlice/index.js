import { createSlice } from "@reduxjs/toolkit";

// Réponses du questionnaire, données une seule fois par voyageur.
// avoidTags : null = préférences pas encore données ; [] = données sans rien refuser.
// trip : dernier séjour saisi ({ tripId, departureDate, returnDate, days }), null sinon.
const preferencesSlice = createSlice({
  name: "preferences",
  initialState: {
    avoidTags: null,
    trip: null,
  },
  reducers: {
    setAvoidTags: (state, action) => {
      state.avoidTags = action.payload;
    },
    setTrip: (state, action) => {
      state.trip = action.payload;
    },
    restorePreferences: (state, action) => {
      state.avoidTags = action.payload?.avoidTags ?? null;
      state.trip = action.payload?.trip ?? null;
    },
    clearPreferences: (state) => {
      state.avoidTags = null;
      state.trip = null;
    },
  },
});

export const { setAvoidTags, setTrip, restorePreferences, clearPreferences } = preferencesSlice.actions;
export default preferencesSlice.reducer;

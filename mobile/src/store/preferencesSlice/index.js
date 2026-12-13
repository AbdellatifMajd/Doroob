import { createSlice } from "@reduxjs/toolkit";

// Tags du dernier questionnaire (ce que le voyageur veut éviter).
// null = questionnaire pas encore rempli ; [] = rempli sans rien refuser.
const preferencesSlice = createSlice({
  name: "preferences",
  initialState: {
    avoidTags: null,
  },
  reducers: {
    setAvoidTags: (state, action) => {
      state.avoidTags = action.payload;
    },
    clearPreferences: (state) => {
      state.avoidTags = null;
    },
  },
});

export const { setAvoidTags, clearPreferences } = preferencesSlice.actions;
export default preferencesSlice.reducer;

import { createSlice } from "@reduxjs/toolkit";

const authSlice = createSlice({
  name: "auth",
  initialState: {
    isAuthenticated: false,
    token: null,
    user: null,
    // false tant que la session enregistrée n'a pas été relue au lancement de l'app
    sessionChecked: false,
  },
  reducers: {
    // payload : { user, token } renvoyé par l'API Laravel
    login: (state, action) => {
      state.isAuthenticated = true;
      state.token = action.payload.token;
      state.user = action.payload.user;
    },
    logout: (state) => {
      state.isAuthenticated = false;
      state.token = null;
      state.user = null;
    },
    sessionChecked: (state) => {
      state.sessionChecked = true;
    },
  },
});

export const { login, logout, sessionChecked } = authSlice.actions;
export default authSlice.reducer;

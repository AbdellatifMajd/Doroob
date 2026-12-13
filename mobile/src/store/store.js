import { configureStore } from "@reduxjs/toolkit";
import authReducer from "./authSlice/index";
import preferencesReducer from "./preferencesSlice/index";

export const store = configureStore({
  reducer: {
    auth: authReducer,
    preferences: preferencesReducer,
  },
});

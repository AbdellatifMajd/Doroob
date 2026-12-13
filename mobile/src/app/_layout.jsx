import "../../global.css";
import "../i18next";
import { useEffect } from "react";
import { Stack } from "expo-router";
import { Provider, useDispatch } from "react-redux";
import { store } from "../store/store";
import { restoreSession } from "../store/authSlice/session";

function SessionRestorer() {
  const dispatch = useDispatch();

  useEffect(() => {
    restoreSession(dispatch);
  }, [dispatch]);

  return null;
}

export default function RootLayout() {
  return (
    <Provider store={store}>
      <SessionRestorer />
      <Stack screenOptions={{ headerShown: false }} />
    </Provider>
  );
}

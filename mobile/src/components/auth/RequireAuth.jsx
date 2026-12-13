import React from "react";
import { View, ActivityIndicator } from "react-native";
import { Redirect } from "expo-router";
import { useSelector } from "react-redux";

/**
 * Page réservée aux utilisateurs connectés : sinon, inscription,
 * puis retour à `redirect` une fois le compte créé.
 */
export default function RequireAuth({ redirect, children }) {
  const { isAuthenticated, sessionChecked } = useSelector((state) => state.auth);

  if (!sessionChecked) {
    return (
      <View className="flex-1 bg-background items-center justify-center">
        <ActivityIndicator size="large" color="#4b2e1e" />
      </View>
    );
  }

  if (!isAuthenticated) {
    return <Redirect href={{ pathname: "/auth/SignupPage", params: { redirect } }} />;
  }

  return children;
}

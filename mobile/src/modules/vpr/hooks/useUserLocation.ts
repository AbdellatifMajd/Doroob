/**
 * Location permission only. The map draws the blue "you are here" dot itself,
 * and only once the tourist has allowed it.
 */
import * as Location from "expo-location";
import { Linking } from "react-native";

export function useUserLocation() {
  const [permission, requestPermission] = Location.useForegroundPermissions();

  return {
    granted: permission?.granted ?? false,
    canAsk: permission?.canAskAgain ?? true,
    request: () => void requestPermission(),
    openSettings: () => void Linking.openSettings(),
  };
}

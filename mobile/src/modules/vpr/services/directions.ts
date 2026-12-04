/**
 * Walking directions are computed by the phone's maps app (a real routing
 * service). Doroob never draws a fake straight-line route.
 */
import { Linking, Platform } from "react-native";
import { Coordinates } from "../types";

export function walkingDirectionsUrl(
  { latitude, longitude }: Coordinates,
  platform: string = Platform.OS,
): string {
  const destination = `${latitude},${longitude}`;
  if (platform === "ios") {
    return `https://maps.apple.com/?daddr=${destination}&dirflg=w`;
  }
  return `https://www.google.com/maps/dir/?api=1&destination=${destination}&travelmode=walking`;
}

export async function openWalkingDirections(destination: Coordinates): Promise<boolean> {
  try {
    await Linking.openURL(walkingDirectionsUrl(destination));
    return true;
  } catch {
    return false;
  }
}

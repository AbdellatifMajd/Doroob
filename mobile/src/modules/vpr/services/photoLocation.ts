/**
 * Where a photo was taken, sent with it as an optional hint: never required, never stored.
 * - Gallery photo: the position saved in the photo (EXIF), when the platform keeps it.
 * - Camera photo: the phone's position, only if the shot is recent and location access was
 *   already allowed (the scanner never asks for it). The current position is never sent
 *   for a gallery photo: it says nothing about where that photo was taken.
 */
import * as Location from "expo-location";
import { Photo, PhotoLocation } from "../types";

const RECENT_SHOT_MS = 10 * 60_000;
const MAX_POSITION_AGE_MS = 2 * 60_000;
const POSITION_TIMEOUT_MS = 3_000;

export async function locationForUpload(
  photo: Photo,
  now: number = Date.now(),
): Promise<PhotoLocation | undefined> {
  if (photo.location) return photo.location;
  if (!photo.takenAt || now - photo.takenAt > RECENT_SHOT_MS) return undefined;
  try {
    const permission = await Location.getForegroundPermissionsAsync();
    if (!permission.granted) return undefined;
    const position =
      (await Location.getLastKnownPositionAsync({ maxAge: MAX_POSITION_AGE_MS })) ??
      (await withTimeout(
        Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced }),
        POSITION_TIMEOUT_MS,
      ));
    if (!position) return undefined;
    const { latitude, longitude, accuracy } = position.coords;
    return { latitude, longitude, accuracyMeters: accuracy ?? undefined, source: "device" };
  } catch {
    return undefined; // no position: the backend searches everywhere, as without GPS
  }
}

/** GPS tags from the picker: signed decimals on Android, unsigned + N/S/E/W reference on iOS. */
export function exifLocation(
  exif: Record<string, unknown> | null | undefined,
): PhotoLocation | undefined {
  if (!exif) return undefined;
  const latitude = signedDegrees(exif.GPSLatitude, exif.GPSLatitudeRef, "S");
  const longitude = signedDegrees(exif.GPSLongitude, exif.GPSLongitudeRef, "W");
  if (latitude === undefined || longitude === undefined) return undefined;
  if (Math.abs(latitude) > 90 || Math.abs(longitude) > 180) return undefined;
  if (latitude === 0 && longitude === 0) return undefined; // position removed by the system
  const error = Number(exif.GPSHPositioningError);
  const accuracyMeters = Number.isFinite(error) && error > 0 ? error : undefined;
  return { latitude, longitude, accuracyMeters, source: "exif" };
}

function signedDegrees(value: unknown, ref: unknown, negative: string): number | undefined {
  if (value === null || value === undefined || value === "") return undefined;
  const degrees = Number(value);
  if (!Number.isFinite(degrees)) return undefined;
  if (typeof ref !== "string" || !ref) return degrees;
  return ref.toUpperCase().startsWith(negative) ? -Math.abs(degrees) : Math.abs(degrees);
}

function withTimeout<T>(promise: Promise<T>, delayMs: number): Promise<T | null> {
  return Promise.race([
    promise,
    new Promise<null>((resolve) => setTimeout(() => resolve(null), delayMs)),
  ]);
}

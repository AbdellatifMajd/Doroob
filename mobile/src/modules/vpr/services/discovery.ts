/**
 * Single integration point with the tourist "discovery" module.
 * That module (place page) doesn't exist in the app yet, so no link is shown:
 * Doroob never invents tourist information.
 * Once a place route exists, return its href here, for example
 * `{ pathname: "/places/[id]", params: { id: place.id } }`.
 */
import type { Href } from "expo-router";
import { PlaceInfo } from "../types";

export function discoveryHref(_place: PlaceInfo | undefined): Href | null {
  return null;
}

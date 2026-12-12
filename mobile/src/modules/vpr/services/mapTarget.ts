/**
 * What the map shows for a result. Directions are only offered towards an identified place
 * with verified coordinates; an estimated area is a circle, never presented as an exact spot.
 */
import { MapTarget, MatchResult } from "../types";
import type { HistoryEntry } from "./historyStorage";

export function mapTargetForMatch(result: MatchResult, unnamed: string): MapTarget | null {
  if (result.place?.location) {
    return {
      kind: "place",
      title: result.place.name ?? unnamed,
      coordinates: result.place.location,
      cameraArea: result.estimatedCameraLocation,
      attribution: result.place.attribution,
    };
  }
  if (result.estimatedCameraLocation) {
    return { kind: "zone", area: result.estimatedCameraLocation };
  }
  // A response without verified place nor area cannot be placed reliably on the map.
  return null;
}

export function mapTargetForHistory(entry: HistoryEntry, unnamed: string): MapTarget {
  if (entry.radiusMeters) {
    return { kind: "zone", area: { center: entry.coordinates, radiusMeters: entry.radiusMeters } };
  }
  return { kind: "place", title: entry.name ?? unnamed, coordinates: entry.coordinates };
}

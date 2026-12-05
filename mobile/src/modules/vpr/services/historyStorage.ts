/**
 * Local scan history (AsyncStorage). Stores only what is needed to find a place
 * again: never the tourist's photo, never the reference image.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";
import { vprConfig } from "../config";
import { Confidence, Coordinates, MatchResult } from "../types";
import { mapTargetForMatch } from "./mapTarget";

// v1 entries could hold a photo position shown as an exact place: they are not reused.
const STORAGE_KEY = "doroob.vpr.history.v2";
const LEGACY_KEYS = ["doroob.vpr.history.v1"];

export interface HistoryEntry {
  id: string;
  name?: string;
  category?: string;
  /** Verified location of the place, or centre of the estimated area. */
  coordinates: Coordinates;
  /** Present when the place isn't identified: an area, not an exact spot. */
  radiusMeters?: number;
  confidence: Confidence;
  scannedAt: string;
}

/** Null when the result can't be placed reliably on a map (nothing worth finding again). */
export function toHistoryEntry(result: MatchResult, now: Date = new Date()): HistoryEntry | null {
  const target = mapTargetForMatch(result, "");
  if (!target) return null;

  const base = {
    id: `${now.getTime().toString(36)}-${Math.random().toString(36).slice(2, 8)}`,
    confidence: result.confidence,
    scannedAt: now.toISOString(),
  };
  if (target.kind === "place") {
    const { name, category } = result.place ?? {};
    return { ...base, name, category, coordinates: target.coordinates };
  }
  return { ...base, coordinates: target.area.center, radiusMeters: target.area.radiusMeters };
}

export function addEntry(entries: HistoryEntry[], entry: HistoryEntry): HistoryEntry[] {
  return [entry, ...entries].slice(0, vprConfig.historyLimit);
}

export async function loadHistory(): Promise<HistoryEntry[]> {
  void removeLegacyHistory();
  try {
    const raw = await AsyncStorage.getItem(STORAGE_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter(isHistoryEntry) : [];
  } catch {
    return [];
  }
}

export async function saveHistory(entries: HistoryEntry[]): Promise<void> {
  try {
    if (entries.length) await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(entries));
    else await AsyncStorage.removeItem(STORAGE_KEY);
  } catch {
    // History is a convenience: a storage failure must not break the scanner.
  }
}

async function removeLegacyHistory(): Promise<void> {
  try {
    await AsyncStorage.multiRemove(LEGACY_KEYS);
  } catch {
    // Best effort: old entries are simply never read again.
  }
}

function isHistoryEntry(value: unknown): value is HistoryEntry {
  const entry = value as HistoryEntry;
  return (
    typeof entry?.id === "string" &&
    typeof entry.scannedAt === "string" &&
    typeof entry.coordinates?.latitude === "number" &&
    typeof entry.coordinates?.longitude === "number" &&
    (entry.radiusMeters === undefined || typeof entry.radiusMeters === "number") &&
    ["HIGH", "MEDIUM", "LOW"].includes(entry.confidence)
  );
}

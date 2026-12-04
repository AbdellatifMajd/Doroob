/**
 * Local scan history (AsyncStorage). Stores only what is needed to find a place
 * again: never the tourist's photo, never the reference image.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";
import { vprConfig } from "../config";
import { Confidence, Coordinates, MatchResult } from "../types";

const STORAGE_KEY = "doroob.vpr.history.v1";

export interface HistoryEntry {
  id: string;
  name?: string;
  category?: string;
  coordinates: Coordinates;
  confidence: Confidence;
  scannedAt: string;
}

export function toHistoryEntry(result: MatchResult, now: Date = new Date()): HistoryEntry {
  return {
    id: `${now.getTime().toString(36)}-${Math.random().toString(36).slice(2, 8)}`,
    name: result.place?.name,
    category: result.place?.category,
    coordinates: result.location,
    confidence: result.confidence,
    scannedAt: now.toISOString(),
  };
}

export function addEntry(entries: HistoryEntry[], entry: HistoryEntry): HistoryEntry[] {
  return [entry, ...entries].slice(0, vprConfig.historyLimit);
}

export async function loadHistory(): Promise<HistoryEntry[]> {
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

function isHistoryEntry(value: unknown): value is HistoryEntry {
  const entry = value as HistoryEntry;
  return (
    typeof entry?.id === "string" &&
    typeof entry.scannedAt === "string" &&
    typeof entry.coordinates?.latitude === "number" &&
    typeof entry.coordinates?.longitude === "number" &&
    ["HIGH", "MEDIUM", "LOW"].includes(entry.confidence)
  );
}

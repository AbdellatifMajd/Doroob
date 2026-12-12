import { useCallback, useEffect, useRef, useState } from "react";
import {
  addEntry,
  HistoryEntry,
  loadHistory,
  saveHistory,
  toHistoryEntry,
} from "../services/historyStorage";
import { MatchResult } from "../types";

export function useScanHistory() {
  const [entries, setEntries] = useState<HistoryEntry[]>([]);
  const current = useRef<HistoryEntry[]>([]);

  const commit = useCallback((next: HistoryEntry[]) => {
    current.current = next;
    setEntries(next);
    void saveHistory(next);
  }, []);

  useEffect(() => {
    let active = true;
    void loadHistory().then((stored) => {
      // Keeps entries added while the storage was still loading.
      const known = new Set(current.current.map((entry) => entry.id));
      if (active) commit([...current.current, ...stored.filter((e) => !known.has(e.id))]);
    });
    return () => {
      active = false;
    };
  }, [commit]);

  const add = useCallback(
    (result: MatchResult) => {
      const entry = toHistoryEntry(result);
      if (entry) commit(addEntry(current.current, entry));
    },
    [commit],
  );

  const remove = useCallback(
    (id: string) => commit(current.current.filter((entry) => entry.id !== id)),
    [commit],
  );

  const clear = useCallback(() => commit([]), [commit]);

  return { entries, add, remove, clear };
}

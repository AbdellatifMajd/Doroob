import { useCallback, useRef } from "react";
import { Platform } from "react-native";

const IOS_DISMISS_FALLBACK_MS = 650;

/**
 * iOS can't present the system picker or another modal while a modal is
 * still closing: the action waits for the sheet's onDismiss (with a fallback).
 * Elsewhere it runs right away, which keeps the web "user gesture" alive.
 */
export function useAfterSheetDismiss() {
  const pending = useRef<(() => void) | null>(null);

  const flush = useCallback(() => {
    const action = pending.current;
    pending.current = null;
    action?.();
  }, []);

  const schedule = useCallback(
    (action: () => void) => {
      pending.current = action;
      if (Platform.OS === "ios") setTimeout(flush, IOS_DISMISS_FALLBACK_MS);
      else flush();
    },
    [flush],
  );

  return { schedule, flush };
}

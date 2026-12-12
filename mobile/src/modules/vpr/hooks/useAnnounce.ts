import { useEffect } from "react";
import { AccessibilityInfo } from "react-native";

/** Reads a short status aloud for screen reader users when it changes. */
export function useAnnounce(message: string | null) {
  useEffect(() => {
    if (message) AccessibilityInfo.announceForAccessibility(message);
  }, [message]);
}

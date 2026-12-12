/**
 * Colors used from JS (icons, maps, animations). Brand colors mirror
 * tailwind.config.js; status tones meet WCAG AA contrast on their background.
 */
import { Confidence } from "../types";

export const colors = {
  primary: "#9A5B2B",
  dark: "#6D3C28",
  muted: "#7D5A4A",
  background: "#FAF8F4",
  surface: "#FFFFFF",
  border: "#EFE3D8",
  placeholder: "#F3ECE4",
  overlay: "rgba(43, 24, 16, 0.22)",
  scanLine: "#F6D9BD",
  success: "#23663F",
  successBg: "#E7F4EC",
  warning: "#855400",
  warningBg: "#FBF0D9",
  danger: "#B42318",
  dangerBg: "#FDECEA",
  zoneFill: "rgba(154, 91, 43, 0.14)",
} as const;

export type Tone = "success" | "warning" | "danger" | "neutral";

export const toneColors: Record<Tone, { fg: string; bg: string }> = {
  success: { fg: colors.success, bg: colors.successBg },
  warning: { fg: colors.warning, bg: colors.warningBg },
  danger: { fg: colors.danger, bg: colors.dangerBg },
  neutral: { fg: colors.dark, bg: colors.placeholder },
};

export const confidenceTone: Record<Confidence, Tone> = {
  HIGH: "success",
  MEDIUM: "warning",
  LOW: "danger",
};

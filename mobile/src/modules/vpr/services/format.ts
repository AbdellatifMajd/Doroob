import { Coordinates } from "../types";

export function formatDistance(meters: number, language: string): string {
  const useKm = meters >= 1000;
  const value = useKm ? meters / 1000 : Math.round(meters / 10) * 10;
  const formatted = new Intl.NumberFormat(language, {
    maximumFractionDigits: useKm ? 1 : 0,
  }).format(value);
  return `${formatted} ${useKm ? "km" : "m"}`;
}

export function formatCoordinates({ latitude, longitude }: Coordinates): string {
  return `${latitude.toFixed(5)}, ${longitude.toFixed(5)}`;
}

export function formatScanDate(isoDate: string, language: string): string {
  const date = new Date(isoDate);
  try {
    return new Intl.DateTimeFormat(language, {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(date);
  } catch {
    return date.toLocaleString();
  }
}

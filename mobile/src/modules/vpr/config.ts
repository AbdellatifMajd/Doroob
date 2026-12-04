/**
 * VPR module configuration.
 * EXPO_PUBLIC_* values are inlined in the bundle: never put a secret here.
 */

const apiUrl = process.env.EXPO_PUBLIC_VPR_API_URL?.trim() ?? "";

export const vprConfig = {
  /** Full URL of the recognition endpoint (POST multipart). */
  apiUrl,
  /** The mock can never run in a production build. */
  useMock: __DEV__ && process.env.EXPO_PUBLIC_VPR_MOCK === "true",
  mockScenario: process.env.EXPO_PUBLIC_VPR_MOCK_SCENARIO ?? "match",
  requestTimeoutMs: 30_000,
  slowHintAfterMs: 8_000,
  historyLimit: 50,
  upload: {
    standard: { maxDimension: 1600, compress: 0.8 },
    strong: { maxDimension: 1024, compress: 0.6 },
  },
} as const;

/** Production builds only talk to the API over HTTPS. */
export function isApiUrlAllowed(url: string, isDev: boolean = __DEV__): boolean {
  if (!url) return false;
  return isDev || url.startsWith("https://");
}

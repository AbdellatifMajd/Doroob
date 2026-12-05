/**
 * ⚠️ DEVELOPMENT MOCK — not the real VPR service.
 * Only active when EXPO_PUBLIC_VPR_MOCK=true in a development build (see config.ts).
 * Every value below is placeholder data used to test the UX of each state.
 *
 * Pick a scenario with EXPO_PUBLIC_VPR_MOCK_SCENARIO, or at runtime with
 * globalThis.__DOROOB_VPR_MOCK__ = "partial" (dev tools / automated UI tests).
 */
import { Asset } from "expo-asset";
import { vprConfig } from "../config";
import { RecognitionResult, VprError, VprErrorCode } from "../types";
import type { RecognizeRequest } from "./recognizePlace";

const MOCK_DELAY_MS = 2200;

const ERROR_SCENARIOS: Record<string, VprErrorCode> = {
  quota: "QUOTA_EXCEEDED",
  network: "NETWORK",
  timeout: "TIMEOUT",
  unavailable: "SERVICE_UNAVAILABLE",
  "too-large": "IMAGE_TOO_LARGE",
};

export async function mockRecognizePlace({
  refinementToken,
  signal,
}: RecognizeRequest): Promise<RecognitionResult> {
  await wait(MOCK_DELAY_MS, signal);
  // Simulates a backend that merges the second photo with the first one.
  return resolveScenario(refinementToken ? "match" : currentScenario());
}

function currentScenario(): string {
  const runtime = (globalThis as { __DOROOB_VPR_MOCK__?: string })
    .__DOROOB_VPR_MOCK__;
  return runtime ?? vprConfig.mockScenario;
}

function resolveScenario(scenario: string): RecognitionResult {
  const errorCode = ERROR_SCENARIOS[scenario];
  if (errorCode) throw new VprError(errorCode);
  if (scenario === "partial") return mockPartial();
  if (scenario === "none") return { status: "NO_MATCH" };
  if (scenario === "invalid") return { status: "INVALID_IMAGE" };
  return mockMatch();
}

function mockMatch(): RecognitionResult {
  const reference = Asset.fromModule(
    require("../../../../assets/images/koutoubia.webp"),
  );
  const placeLocation = { latitude: 31.6237, longitude: -7.9933 };
  return {
    status: "MATCH_FOUND",
    place: {
      id: "mock-koutoubia",
      name: "Koutoubia (mock)",
      category: "mosque",
      location: placeLocation,
      attribution: "Données de démonstration",
    },
    location: placeLocation,
    confidence: "MEDIUM",
    visualConfidence: "HIGH",
    placeConfidence: "MEDIUM",
    locationConfidence: "LOW",
    referenceImage: {
      url: reference.uri,
      source: "mock",
      author: "Image de démonstration",
    },
  };
}

function mockPartial(): RecognitionResult {
  return {
    status: "PARTIAL_MATCH",
    area: { center: { latitude: 31.6258, longitude: -7.9891 }, radiusMeters: 250 },
    refinementToken: "mock-refinement-token",
  };
}

function wait(delayMs: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, delayMs);
    signal.addEventListener("abort", () => {
      clearTimeout(timer);
      reject(new Error("Aborted"));
    });
  });
}

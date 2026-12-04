/**
 * Domain types of the VPR (Visual Place Recognition) module.
 * The UI only depends on these types, never on the raw API payload.
 */

export type Confidence = "HIGH" | "MEDIUM" | "LOW";

export interface Coordinates {
  latitude: number;
  longitude: number;
}

/** A photo chosen by the tourist. Kept in memory only, never persisted. */
export interface Photo {
  uri: string;
  width: number;
  height: number;
  mimeType?: string;
  /** Web only: the File given by the picker, used for the upload. */
  file?: Blob;
}

export interface PlaceInfo {
  id: string;
  name?: string;
  category?: string;
}

/** Reference image returned by the backend, with the credits required by its licence. */
export interface ReferenceImage {
  url: string;
  source: string;
  author?: string;
  license?: string;
  pageUrl?: string;
}

export interface ProbableArea {
  center: Coordinates;
  radiusMeters: number;
}

export interface MatchResult {
  status: "MATCH_FOUND";
  place?: PlaceInfo;
  location: Coordinates;
  locationLabel?: string;
  confidence: Confidence;
  referenceImage?: ReferenceImage;
}

export interface PartialResult {
  status: "PARTIAL_MATCH";
  area?: ProbableArea;
  /** Present only when the backend can merge a second photo with this scan. */
  refinementToken?: string;
}

export interface NoMatchResult {
  status: "NO_MATCH";
}

export interface InvalidImageResult {
  status: "INVALID_IMAGE";
}

export type RecognitionResult =
  | MatchResult
  | PartialResult
  | NoMatchResult
  | InvalidImageResult;

/** Technical failures, kept apart from the business results above. */
export type VprErrorCode =
  | "NETWORK"
  | "TIMEOUT"
  | "SERVICE_UNAVAILABLE"
  | "RATE_LIMITED"
  | "IMAGE_TOO_LARGE"
  | "INVALID_IMAGE"
  | "QUOTA_EXCEEDED"
  | "BAD_RESPONSE"
  | "NOT_CONFIGURED"
  | "UNKNOWN";

export class VprError extends Error {
  readonly code: VprErrorCode;

  constructor(code: VprErrorCode) {
    super(`VPR error: ${code}`);
    this.name = "VprError";
    this.code = code;
  }
}

export function toVprErrorCode(error: unknown): VprErrorCode {
  return error instanceof VprError ? error.code : "UNKNOWN";
}

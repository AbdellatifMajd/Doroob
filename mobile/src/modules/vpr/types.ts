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

/** Place from the backend catalogue. Its location is verified, unlike the photo's position. */
export interface PlaceInfo {
  id: string;
  name?: string;
  /** Stable code (mosque, garden, cafe...), translated by the app. */
  category?: string;
  location?: Coordinates;
  /** Credit required by the source's licence, e.g. "© OpenStreetMap contributors (ODbL)". */
  attribution?: string;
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
  /** Present only when the place is identified: then its location is the map destination. */
  place?: PlaceInfo;
  /** Map destination: the place's verified location, otherwise the photo's estimated area. */
  location: Coordinates;
  locationLabel?: string;
  /** Overall confidence: never higher than the weakest of the aspects below. */
  confidence: Confidence;
  visualConfidence?: Confidence;
  locationConfidence?: Confidence;
  placeConfidence?: Confidence;
  /** Where the photo was probably taken (not where the photographed place is). */
  estimatedCameraLocation?: ProbableArea;
  referenceImage?: ReferenceImage;
}

export interface PartialResult {
  status: "PARTIAL_MATCH";
  area?: ProbableArea;
  visualConfidence?: Confidence;
  /** Present only when the backend can merge a second photo with this scan. */
  refinementToken?: string;
}

export interface NoMatchResult {
  status: "NO_MATCH";
}

export interface InvalidImageResult {
  status: "INVALID_IMAGE";
}

/** What the map shows: an identified place (with directions) or an uncertain area (without). */
export type MapTarget =
  | { kind: "place"; title: string; coordinates: Coordinates }
  | { kind: "zone"; area: ProbableArea };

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

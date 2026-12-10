/**
 * Domain types of the VPR (Visual Place Recognition) module.
 * The UI only depends on these types, never on the raw API payload.
 */

export type Confidence = "HIGH" | "MEDIUM" | "LOW";

export interface Coordinates {
  latitude: number;
  longitude: number;
}

/** Where a photo was taken, sent as an optional hint. Never stored, never shown. */
export interface PhotoLocation extends Coordinates {
  accuracyMeters?: number;
  /** device: phone position right after the shot; exif: position saved in the photo file. */
  source: "device" | "exif";
}

/** A photo chosen by the tourist. Kept in memory only, never persisted. */
export interface Photo {
  uri: string;
  width: number;
  height: number;
  mimeType?: string;
  /** Web only: the File given by the picker, used for the upload. */
  file?: Blob;
  /** Camera photos: when the shot was taken (ms), to use the phone position only if recent. */
  takenAt?: number;
  /** Gallery photos: position read from the photo's EXIF, when the platform keeps it. */
  location?: PhotoLocation;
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
  license?: string;
  /** Original page, which credits the author: linked discreetly from the enlarged image. */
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
  /** Single confidence shown to the tourist, decided by the backend from its separate checks. */
  confidence: Confidence;
  /** Where the photo was probably taken (not where the photographed place is). */
  estimatedCameraLocation?: ProbableArea;
  referenceImage?: ReferenceImage;
}

export interface PartialResult {
  status: "PARTIAL_MATCH";
  area?: ProbableArea;
  /** Lets the backend combine a second photo with this scan (valid a few minutes). */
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
  | {
      kind: "place";
      title: string;
      coordinates: Coordinates;
      /** Where the photo was probably taken, drawn apart from the destination. */
      cameraArea?: ProbableArea;
      /** Credit required by the place data's licence, shown discreetly on the map. */
      attribution?: string;
    }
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

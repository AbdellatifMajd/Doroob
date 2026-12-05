/**
 * Adapter between the VPR API payload and the domain types.
 * This is the only file that knows the shape of the JSON (see ../README.md).
 * camelCase is the reference contract; snake_case aliases are tolerated.
 */
import {
  Confidence,
  Coordinates,
  MatchResult,
  PartialResult,
  PlaceInfo,
  ProbableArea,
  RecognitionResult,
  ReferenceImage,
  VprError,
  VprErrorCode,
} from "../types";

type Json = Record<string, unknown>;

const QUOTA_CODES = ["QUOTA_EXCEEDED", "GUEST_QUOTA_EXCEEDED"];

function isObject(value: unknown): value is Json {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function field(source: Json, ...keys: string[]): unknown {
  return keys.map((key) => source[key]).find((value) => value !== undefined);
}

function asString(value: unknown): string | undefined {
  if (typeof value === "number") return String(value);
  if (typeof value !== "string") return undefined;
  return value.trim() || undefined;
}

function asNumber(value: unknown): number | undefined {
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}

function parseCoordinates(value: unknown): Coordinates | undefined {
  if (!isObject(value)) return undefined;
  const latitude = asNumber(field(value, "latitude", "lat"));
  const longitude = asNumber(field(value, "longitude", "lng", "lon"));
  if (latitude === undefined || longitude === undefined) return undefined;
  if (Math.abs(latitude) > 90 || Math.abs(longitude) > 180) return undefined;
  return { latitude, longitude };
}

function parseConfidence(value: unknown): Confidence | undefined {
  return value === "HIGH" || value === "MEDIUM" || value === "LOW"
    ? value
    : undefined;
}

function parsePlace(value: unknown): PlaceInfo | undefined {
  if (!isObject(value)) return undefined;
  const id = asString(value.id);
  if (!id) return undefined;
  return {
    id,
    name: asString(value.name),
    category: asString(value.category),
    location: parseCoordinates(value.location),
    attribution: asString(value.attribution),
  };
}

function parseReferenceImage(value: unknown): ReferenceImage | undefined {
  if (!isObject(value)) return undefined;
  const url = asString(value.url);
  if (!url || !/^https?:\/\//.test(url)) return undefined;
  return {
    url,
    source: asString(value.source) ?? "unknown",
    author: asString(field(value, "author", "credit")),
    license: asString(value.license),
    pageUrl: asString(field(value, "pageUrl", "page_url")),
  };
}

function parseArea(value: unknown): ProbableArea | undefined {
  if (!isObject(value)) return undefined;
  const center = parseCoordinates(value.center);
  const radiusMeters = asNumber(field(value, "radiusMeters", "radius_meters"));
  if (!center || !radiusMeters || radiusMeters <= 0) return undefined;
  return { center, radiusMeters };
}

function parseMatch(body: Json): MatchResult {
  const location = parseCoordinates(body.location);
  const confidence = parseConfidence(body.confidence);
  if (!location || !confidence) throw new VprError("BAD_RESPONSE");

  const locationLabel = isObject(body.location)
    ? asString(field(body.location, "label", "address"))
    : undefined;

  return {
    status: "MATCH_FOUND",
    place: parsePlace(body.place),
    location,
    locationLabel,
    confidence,
    visualConfidence: parseConfidence(field(body, "visualConfidence", "visual_confidence")),
    locationConfidence: parseConfidence(field(body, "locationConfidence", "location_confidence")),
    placeConfidence: parseConfidence(field(body, "placeConfidence", "place_confidence")),
    estimatedCameraLocation: parseArea(
      field(body, "estimatedCameraLocation", "estimated_camera_location"),
    ),
    referenceImage: parseReferenceImage(
      field(body, "referenceImage", "reference_image"),
    ),
  };
}

function parsePartial(body: Json): PartialResult {
  return {
    status: "PARTIAL_MATCH",
    area: parseArea(field(body, "probableArea", "probable_area", "area")),
    visualConfidence: parseConfidence(field(body, "visualConfidence", "visual_confidence")),
    refinementToken: asString(
      field(body, "refinementToken", "refinement_token"),
    ),
  };
}

/** Turns a successful (2xx) response body into a business result. */
export function parseRecognition(body: unknown): RecognitionResult {
  if (!isObject(body)) throw new VprError("BAD_RESPONSE");

  switch (body.status) {
    case "MATCH_FOUND":
      return parseMatch(body);
    case "PARTIAL_MATCH":
      return parsePartial(body);
    case "NO_MATCH":
      return { status: "NO_MATCH" };
    case "INVALID_IMAGE":
      return { status: "INVALID_IMAGE" };
    default:
      if (QUOTA_CODES.includes(String(body.status))) {
        throw new VprError("QUOTA_EXCEEDED");
      }
      throw new VprError("BAD_RESPONSE");
  }
}

function bodyCode(body: unknown): string | undefined {
  if (!isObject(body)) return undefined;
  return asString(field(body, "code", "status", "error"))?.toUpperCase();
}

/** Maps a non-2xx response to an error code the UI can explain. */
export function errorCodeFromResponse(
  httpStatus: number,
  body: unknown,
): VprErrorCode {
  const code = bodyCode(body);
  if (code && QUOTA_CODES.includes(code)) return "QUOTA_EXCEEDED";
  if (code === "INVALID_IMAGE") return "INVALID_IMAGE";
  if (httpStatus === 413) return "IMAGE_TOO_LARGE";
  if (httpStatus === 415 || httpStatus === 422) return "INVALID_IMAGE";
  if (httpStatus === 429) return "RATE_LIMITED";
  if (httpStatus >= 500) return "SERVICE_UNAVAILABLE";
  return "UNKNOWN";
}

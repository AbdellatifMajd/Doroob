/**
 * Explicit state machine of the scanner screen.
 * One discriminated union instead of independent booleans: contradictory
 * states (loading + result, error + match…) cannot be represented.
 * Pure functions only, so the transitions are easy to test.
 */
import {
  MatchResult,
  PartialResult,
  Photo,
  RecognitionResult,
  VprErrorCode,
} from "../types";

/** Context of a second photo taken after an uncertain result. */
export interface RefineContext {
  firstPhoto: Photo;
  partial: PartialResult;
}

export type ScanErrorCode = Exclude<VprErrorCode, "QUOTA_EXCEEDED">;

export type ScannerState =
  | { status: "IDLE" }
  | { status: "SELECTING_IMAGE"; returnTo: ScannerState; refine?: RefineContext }
  | { status: "IMAGE_SELECTED"; photo: Photo; refine?: RefineContext }
  | { status: "PROCESSING"; photo: Photo; requestId: number; refine?: RefineContext }
  | { status: "MATCH_FOUND"; photo: Photo; result: MatchResult }
  | { status: "PARTIAL_MATCH"; photo: Photo; result: PartialResult }
  | { status: "NO_MATCH"; photo: Photo }
  | { status: "ERROR"; photo: Photo; error: ScanErrorCode; refine?: RefineContext }
  | { status: "QUOTA_EXCEEDED"; photo: Photo; refine?: RefineContext };

export type ScannerEvent =
  | { type: "OPEN_SOURCE" }
  | { type: "ADD_SECOND_PHOTO" }
  | { type: "SELECTION_CANCELLED" }
  | { type: "PHOTO_SELECTED"; photo: Photo }
  | { type: "PHOTO_REMOVED" }
  | { type: "SUBMIT"; requestId: number }
  | { type: "CANCEL" }
  | { type: "RESOLVED"; requestId: number; result: RecognitionResult }
  | { type: "FAILED"; requestId: number; error: VprErrorCode }
  | { type: "AUTHENTICATED" }
  | { type: "RESET" };

export const initialScannerState: ScannerState = { status: "IDLE" };

export function scannerReducer(
  state: ScannerState,
  event: ScannerEvent,
): ScannerState {
  switch (event.type) {
    case "OPEN_SOURCE":
      return openSource(state);
    case "ADD_SECOND_PHOTO":
      return addSecondPhoto(state);
    case "SELECTION_CANCELLED":
      return state.status === "SELECTING_IMAGE" ? state.returnTo : state;
    case "PHOTO_SELECTED":
      return selectPhoto(state, event.photo);
    case "PHOTO_REMOVED":
      return removePhoto(state);
    case "SUBMIT":
      return submit(state, event.requestId);
    case "CANCEL":
      return cancel(state);
    case "RESOLVED":
      return isCurrentRequest(state, event.requestId)
        ? resolve(state, event.result)
        : state;
    case "FAILED":
      return isCurrentRequest(state, event.requestId)
        ? fail(state, event.error)
        : state;
    case "AUTHENTICATED":
      return state.status === "QUOTA_EXCEEDED"
        ? { status: "IMAGE_SELECTED", photo: state.photo, refine: state.refine }
        : state;
    case "RESET":
      return initialScannerState;
  }
}

/** Photo shown on screen for a given state (none when idle). */
export function photoOf(state: ScannerState): Photo | undefined {
  if (state.status === "IDLE") return undefined;
  if (state.status === "SELECTING_IMAGE") return photoOf(state.returnTo);
  return state.photo;
}

/** Every photo the state still needs, so the others can be cleaned up. */
export function photosInUse(state: ScannerState): Photo[] {
  const photos = [photoOf(state), refineOf(state)?.firstPhoto];
  if (state.status === "SELECTING_IMAGE") photos.push(...photosInUse(state.returnTo));
  return photos.filter((photo): photo is Photo => Boolean(photo));
}

export function refineOf(state: ScannerState): RefineContext | undefined {
  return "refine" in state ? state.refine : undefined;
}

/** State displayed behind the source sheet. */
export function visibleState(state: ScannerState): ScannerState {
  return state.status === "SELECTING_IMAGE" ? state.returnTo : state;
}

function openSource(state: ScannerState): ScannerState {
  if (state.status === "PROCESSING" || state.status === "SELECTING_IMAGE") {
    return state;
  }
  return { status: "SELECTING_IMAGE", returnTo: state, refine: refineOf(state) };
}

function addSecondPhoto(state: ScannerState): ScannerState {
  if (state.status !== "PARTIAL_MATCH") return state;
  const refine = { firstPhoto: state.photo, partial: state.result };
  return { status: "SELECTING_IMAGE", returnTo: state, refine };
}

function selectPhoto(state: ScannerState, photo: Photo): ScannerState {
  const refine = state.status === "SELECTING_IMAGE" ? state.refine : undefined;
  return { status: "IMAGE_SELECTED", photo, refine };
}

function removePhoto(state: ScannerState): ScannerState {
  if (state.status !== "IMAGE_SELECTED") return state;
  if (!state.refine) return initialScannerState;
  const { firstPhoto, partial } = state.refine;
  return { status: "PARTIAL_MATCH", photo: firstPhoto, result: partial };
}

function submit(state: ScannerState, requestId: number): ScannerState {
  const canSubmit =
    state.status === "IMAGE_SELECTED" || state.status === "ERROR";
  if (!canSubmit) return state;
  return { status: "PROCESSING", photo: state.photo, requestId, refine: state.refine };
}

function cancel(state: ScannerState): ScannerState {
  if (state.status !== "PROCESSING") return state;
  return { status: "IMAGE_SELECTED", photo: state.photo, refine: state.refine };
}

function isCurrentRequest(state: ScannerState, requestId: number): boolean {
  return state.status === "PROCESSING" && state.requestId === requestId;
}

function resolve(state: ScannerState, result: RecognitionResult): ScannerState {
  if (state.status !== "PROCESSING") return state;
  const { photo, refine } = state;

  switch (result.status) {
    case "MATCH_FOUND":
      return { status: "MATCH_FOUND", photo, result };
    case "PARTIAL_MATCH":
      return { status: "PARTIAL_MATCH", photo, result };
    case "NO_MATCH":
      return { status: "NO_MATCH", photo };
    case "INVALID_IMAGE":
      return { status: "ERROR", photo, error: "INVALID_IMAGE", refine };
  }
}

function fail(state: ScannerState, error: VprErrorCode): ScannerState {
  if (state.status !== "PROCESSING") return state;
  const { photo, refine } = state;
  if (error === "QUOTA_EXCEEDED") return { status: "QUOTA_EXCEEDED", photo, refine };
  return { status: "ERROR", photo, error, refine };
}

/**
 * Scanner logic: state machine + side effects (optimization, HTTP call,
 * cancellation, cleanup). Temporary state stays local to the screen, not in Redux.
 */
import { useCallback, useEffect, useMemo, useReducer, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useSelector } from "react-redux";
import { recognizePlace, RecognizeRequest } from "../api/recognizePlace";
import { devLog } from "../devLog";
import {
  initialScannerState,
  photosInUse,
  refineOf,
  scannerReducer,
  ScannerState,
} from "../model/scannerMachine";
import { optimizePhoto, OptimizeLevel } from "../services/optimizePhoto";
import { locationForUpload } from "../services/photoLocation";
import { deleteTempFile } from "../services/tempFiles";
import { MatchResult, Photo, RecognitionResult, toVprErrorCode } from "../types";

interface AuthSlice {
  auth: { isAuthenticated: boolean; token?: string };
}

interface Options {
  onMatch?: (result: MatchResult) => void;
}

export function useVprScanner({ onMatch }: Options = {}) {
  const [state, dispatch] = useReducer(scannerReducer, initialScannerState);
  const inFlight = useRef<AbortController | null>(null);
  const lastRequestId = useRef(0);
  const { i18n } = useTranslation();
  const auth = useSelector((root: AuthSlice) => root.auth);

  usePhotoCleanup(state);
  useAbortOnUnmount(inFlight);

  useEffect(() => {
    if (auth.isAuthenticated && state.status === "QUOTA_EXCEEDED") {
      dispatch({ type: "AUTHENTICATED" });
    }
  }, [auth.isAuthenticated, state.status]);

  const abortInFlight = useCallback(() => {
    inFlight.current?.abort();
    inFlight.current = null;
  }, []);

  const run = useCallback(
    async (level: OptimizeLevel) => {
      const canRun = state.status === "IMAGE_SELECTED" || state.status === "ERROR";
      // The ref blocks a second tap before React has re-rendered.
      if (!canRun || inFlight.current) return;

      const controller = new AbortController();
      const requestId = ++lastRequestId.current;
      inFlight.current = controller;
      dispatch({ type: "SUBMIT", requestId });

      try {
        const result = await recognizeOptimized(state.photo, level, {
          refinementToken: refineOf(state)?.partial.refinementToken,
          language: i18n.language,
          authToken: auth.token,
          signal: controller.signal,
        });
        if (controller.signal.aborted) return;
        dispatch({ type: "RESOLVED", requestId, result });
        if (result.status === "MATCH_FOUND") onMatch?.(result);
      } catch (error) {
        if (controller.signal.aborted) return;
        dispatch({ type: "FAILED", requestId, error: toVprErrorCode(error) });
      } finally {
        if (inFlight.current === controller) inFlight.current = null;
      }
    },
    [state, i18n.language, auth.token, onMatch],
  );

  // Stable identities: safe to pass to effects and child hooks.
  const stableActions = useMemo(
    () => ({
      openSource: () => dispatch({ type: "OPEN_SOURCE" }),
      addSecondPhoto: () => dispatch({ type: "ADD_SECOND_PHOTO" }),
      cancelSelection: () => dispatch({ type: "SELECTION_CANCELLED" }),
      selectPhoto: (photo: Photo) => {
        abortInFlight();
        dispatch({ type: "PHOTO_SELECTED", photo });
      },
      removePhoto: () => dispatch({ type: "PHOTO_REMOVED" }),
      cancel: () => {
        abortInFlight();
        dispatch({ type: "CANCEL" });
      },
    }),
    [abortInFlight],
  );

  const actions = useMemo(
    () => ({
      ...stableActions,
      submit: () => run("standard"),
      retryWithSmallerImage: () => run("strong"),
    }),
    [stableActions, run],
  );

  return { state, actions };
}

export type ScannerActions = ReturnType<typeof useVprScanner>["actions"];

async function recognizeOptimized(
  photo: Photo,
  level: OptimizeLevel,
  request: Omit<RecognizeRequest, "photo">,
): Promise<RecognitionResult> {
  const startedAt = Date.now();
  const [optimized, location] = await Promise.all([
    optimizePhoto(photo, level),
    locationForUpload(photo),
  ]);
  devLog(
    `photo préparée : ${optimized.width} x ${optimized.height} px JPEG en ${Date.now() - startedAt} ms`,
  );
  try {
    return await recognizePlace({ ...request, photo: optimized, location });
  } finally {
    if (optimized.uri !== photo.uri) deleteTempFile(optimized.uri);
  }
}

/** Deletes the temporary files of the photos the screen no longer shows. */
function usePhotoCleanup(state: ScannerState) {
  const tracked = useRef<Photo[]>([]);

  useEffect(() => {
    const current = photosInUse(state);
    const kept = new Set(current.map((photo) => photo.uri));
    tracked.current
      .filter((photo) => !kept.has(photo.uri))
      .forEach((photo) => deleteTempFile(photo.uri));
    tracked.current = current;
  }, [state]);

  useEffect(() => {
    const ref = tracked;
    return () => ref.current.forEach((photo) => deleteTempFile(photo.uri));
  }, []);
}

function useAbortOnUnmount(inFlight: { current: AbortController | null }) {
  useEffect(() => () => inFlight.current?.abort(), [inFlight]);
}

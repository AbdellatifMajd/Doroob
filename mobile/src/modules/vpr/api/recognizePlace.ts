/**
 * HTTP client of the VPR service: one synchronous POST per photo.
 * Cancelling here only stops waiting on the phone; the server may finish its work.
 */
import { fetch } from "expo/fetch";
import { isApiUrlAllowed, vprConfig } from "../config";
import { devLog } from "../devLog";
import { Photo, PhotoLocation, RecognitionResult, VprError } from "../types";
import { errorCodeFromResponse, parseRecognition } from "./contract";
import { mockRecognizePlace } from "./mockRecognizePlace";
import { appendPhoto } from "./uploadPart";

export interface RecognizeRequest {
  photo: Photo;
  /** Where the photo was taken, if known: helps the backend, never required. */
  location?: PhotoLocation;
  refinementToken?: string;
  language: string;
  authToken?: string;
  signal: AbortSignal;
}

export async function recognizePlace(
  request: RecognizeRequest,
): Promise<RecognitionResult> {
  if (vprConfig.useMock) {
    devLog("MOCK actif (EXPO_PUBLIC_VPR_MOCK=true) : réponse simulée, service non appelé");
    return mockRecognizePlace(request);
  }
  if (!isApiUrlAllowed(vprConfig.apiUrl)) {
    devLog(`EXPO_PUBLIC_VPR_API_URL vide ou refusée : "${vprConfig.apiUrl}"`);
    throw new VprError("NOT_CONFIGURED");
  }

  const startedAt = Date.now();
  const response = await send(request);
  const body = await readJson(response);
  devLog(
    `POST ${vprConfig.apiUrl} → HTTP ${response.status} ${outcomeOf(body)}` +
      ` en ${Date.now() - startedAt} ms (envoi de la photo compris)` +
      ` | position : ${describeLocation(request.location)}` +
      ` | révision du service : ${response.headers.get("x-vpr-revision") ?? "inconnue"}`,
  );
  if (!response.ok) {
    throw new VprError(errorCodeFromResponse(response.status, body));
  }
  return parseRecognition(body);
}

async function send(request: RecognizeRequest): Promise<Response> {
  const timeout = linkTimeout(request.signal, vprConfig.requestTimeoutMs);
  try {
    return await fetch(vprConfig.apiUrl, {
      method: "POST",
      headers: buildHeaders(request),
      body: await buildForm(request),
      signal: timeout.signal,
    });
  } catch (error) {
    if (timeout.expired()) {
      devLog(`pas de réponse de ${vprConfig.apiUrl} après ${vprConfig.requestTimeoutMs} ms`);
      throw new VprError("TIMEOUT");
    }
    if (request.signal.aborted) throw error;
    logUnreachable(error);
    throw new VprError("NETWORK");
  } finally {
    timeout.dispose();
  }
}

async function buildForm(request: RecognizeRequest): Promise<FormData> {
  const form = new FormData();
  await appendPhoto(form, request.photo);
  if (request.refinementToken) {
    form.append("refinement_token", request.refinementToken);
  }
  appendLocation(form, request.location);
  return form;
}

function appendLocation(form: FormData, location?: PhotoLocation): void {
  if (!location) return;
  form.append("latitude", String(location.latitude));
  form.append("longitude", String(location.longitude));
  form.append("location_source", location.source);
  if (location.accuracyMeters !== undefined) {
    form.append("location_accuracy_m", String(Math.round(location.accuracyMeters)));
  }
}

/** Never the coordinates themselves, even in development logs. */
function describeLocation(location?: PhotoLocation): string {
  if (!location) return "non envoyée";
  const accuracy = location.accuracyMeters === undefined
    ? "précision inconnue"
    : `±${Math.round(location.accuracyMeters)} m`;
  return `${location.source}, ${accuracy}`;
}

function buildHeaders({ language, authToken }: RecognizeRequest) {
  const headers: Record<string, string> = {
    Accept: "application/json",
    "Accept-Language": language,
  };
  if (authToken) headers.Authorization = `Bearer ${authToken}`;
  return headers;
}

/** Most common cause on a real phone: the computer running the service is not reachable. */
function logUnreachable(error: unknown): void {
  const healthUrl = vprConfig.apiUrl.replace(/\/recognitions\/?$/, "/health");
  devLog(
    `${vprConfig.apiUrl} injoignable (${String(error)}). Ouvre ${healthUrl} dans le ` +
      "navigateur du téléphone : même Wi-Fi, IP du Mac (pas localhost), pare-feu macOS.",
  );
}

function outcomeOf(body: unknown): string {
  const { status, code } = (body ?? {}) as { status?: unknown; code?: unknown };
  return String(status ?? code ?? "");
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

/** Aborts when the caller aborts or when the delay expires, and remembers which. */
function linkTimeout(external: AbortSignal, delayMs: number) {
  const controller = new AbortController();
  let expired = false;
  const abort = () => controller.abort();
  const timer = setTimeout(() => {
    expired = true;
    abort();
  }, delayMs);

  if (external.aborted) abort();
  else external.addEventListener("abort", abort);

  return {
    signal: controller.signal,
    expired: () => expired,
    dispose: () => {
      clearTimeout(timer);
      external.removeEventListener("abort", abort);
    },
  };
}

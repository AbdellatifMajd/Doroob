/**
 * HTTP client of the VPR service: one synchronous POST per photo.
 * Cancelling here only stops waiting on the phone; the server may finish its work.
 */
import { fetch } from "expo/fetch";
import { isApiUrlAllowed, vprConfig } from "../config";
import { devLog } from "../devLog";
import { Photo, RecognitionResult, VprError } from "../types";
import { errorCodeFromResponse, parseRecognition } from "./contract";
import { mockRecognizePlace } from "./mockRecognizePlace";
import { appendPhoto } from "./uploadPart";

export interface RecognizeRequest {
  photo: Photo;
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
      ` en ${Date.now() - startedAt} ms (envoi de la photo compris)`,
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
  return form;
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

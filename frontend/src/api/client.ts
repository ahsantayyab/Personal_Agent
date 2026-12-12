/** Minimal typed fetch wrapper for the Alexa API (same origin, `/api/...`). */

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number | null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const DEFAULT_TIMEOUT_MS = 8000;

/** Required by the backend on state-changing requests (blocks cross-site requests). */
export const CLIENT_HEADERS = { "X-Alexa-Client": "web" } as const;

/** Fired when the server says the session is missing or expired: the app shows the login screen. */
export const AUTH_REQUIRED = "alexa:auth-required";
const LOGIN_REQUIRED_DETAIL = "Login required";

/** Extract FastAPI's `{"detail": ...}` message when there is one. */
export async function errorFromResponse(response: Response): Promise<ApiError> {
  let message = `Request failed with status ${response.status}`;
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") message = body.detail;
    else if (Array.isArray(body?.detail) && body.detail[0]?.msg) message = body.detail[0].msg;
  } catch {
    /* not JSON */
  }
  if (response.status === 401 && message === LOGIN_REQUIRED_DETAIL) {
    window.dispatchEvent(new Event(AUTH_REQUIRED));
  }
  return new ApiError(message, response.status);
}

export async function apiRequest<T>(
  method: "GET" | "POST" | "PATCH" | "DELETE",
  path: string,
  body?: unknown,
  timeoutMs = DEFAULT_TIMEOUT_MS,
): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`/api${path}`, {
      method,
      headers: {
        ...CLIENT_HEADERS,
        Accept: "application/json",
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      credentials: "same-origin",
      signal: controller.signal,
    });
    if (!response.ok) throw await errorFromResponse(response);
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    const reason = controller.signal.aborted ? "Request timed out" : "Cannot reach Alexa server";
    throw new ApiError(reason, null);
  } finally {
    clearTimeout(timer);
  }
}

export const apiGet = <T>(path: string, timeoutMs?: number) =>
  apiRequest<T>("GET", path, undefined, timeoutMs);

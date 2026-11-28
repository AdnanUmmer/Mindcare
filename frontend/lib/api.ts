/**
 * Browser-side client for the Django API (proxied at /api/v1 by next.config.ts).
 *
 * - Sends the session cookie (same origin) and the CSRF token on unsafe methods.
 * - Turns DRF error bodies into one ApiError with a readable message and per-field errors.
 * - Never logs request or response bodies: they can hold health or contact data.
 */

export const API_BASE = "/api/v1";

export type FieldErrors = Record<string, string[]>;

export class ApiError extends Error {
  readonly status: number;
  readonly fields: FieldErrors;
  readonly body: unknown;

  constructor(status: number, message: string, fields: FieldErrors = {}, body: unknown = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.fields = fields;
    this.body = body;
  }
}

const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export function readCookie(name: string, cookieString: string = globalThis.document?.cookie ?? "") {
  for (const part of cookieString.split(";")) {
    const [key, ...rest] = part.trim().split("=");
    if (key === name) return decodeURIComponent(rest.join("="));
  }
  return null;
}

let csrfPromise: Promise<void> | null = null;

/** Make sure the csrftoken cookie exists. Django sets it from GET auth/csrf/. */
export async function ensureCsrf(): Promise<string> {
  let token = readCookie("csrftoken");
  if (token) return token;
  csrfPromise ??= fetch(`${API_BASE}/auth/csrf/`, { credentials: "same-origin" }).then(() => {
    csrfPromise = null;
  });
  await csrfPromise;
  token = readCookie("csrftoken");
  if (!token) throw new ApiError(0, "We couldn't start a secure session. Please refresh the page.");
  return token;
}

function asStrings(value: unknown): string[] {
  if (Array.isArray(value)) return value.flatMap(asStrings);
  if (typeof value === "string") return [value];
  if (value && typeof value === "object") return Object.values(value).flatMap(asStrings);
  return [];
}

const GENERIC: Record<number, string> = {
  0: "We couldn't reach MindCare. Check your connection and try again.",
  401: "Please log in to continue.",
  403: "You don't have access to this page.",
  404: "We couldn't find that.",
  409: "That can't be done right now. Refresh the page and try again.",
  413: "That file is too large.",
  429: "Too many attempts. Please wait a little and try again.",
};

/** Convert a DRF error body into a message and field errors. Exported for tests. */
export function parseError(status: number, body: unknown): ApiError {
  const fields: FieldErrors = {};
  let message = "";
  if (body && typeof body === "object" && !Array.isArray(body)) {
    for (const [key, value] of Object.entries(body as Record<string, unknown>)) {
      if (key === "detail" || key === "non_field_errors") {
        message ||= asStrings(value).join(" ");
      } else {
        const list = asStrings(value);
        if (list.length) fields[key] = list;
      }
    }
  } else if (Array.isArray(body)) {
    message = asStrings(body).join(" ");
  }
  if (!message) {
    message = Object.keys(fields).length
      ? "Please check the highlighted fields."
      : (GENERIC[status] ?? "Something went wrong. Please try again.");
  }
  return new ApiError(status, message, fields, body);
}

export interface RequestOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
}

export async function api<T = unknown>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = { Accept: "application/json" };
  let body: BodyInit | undefined;

  if (options.body instanceof FormData) {
    body = options.body; // the browser sets the multipart boundary
  } else if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }
  if (UNSAFE.has(method)) headers["X-CSRFToken"] = await ensureCsrf();

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body,
      credentials: "same-origin",
      cache: "no-store",
      signal: options.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw parseError(0, null);
  }

  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!res.ok) throw parseError(res.status, data);
  return data as T;
}

import { z } from "zod";

import { publicConfig } from "@/lib/config";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

const errorEnvelope = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    request_id: z.string().nullable().optional(),
    details: z.array(z.record(z.string(), z.unknown())).optional(),
  }),
});

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly requestId?: string | null,
    readonly details?: Record<string, unknown>[],
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Turns any failed response into an ApiError, whether or not it has our error shape. */
export async function toApiError(response: Response): Promise<ApiError> {
  const body: unknown = await response.json().catch(() => null);
  const parsed = errorEnvelope.safeParse(body);
  if (parsed.success) {
    const { code, message, request_id, details } = parsed.data.error;
    return new ApiError(response.status, code, message, request_id, details);
  }
  return new ApiError(response.status, "http_error", `Request failed (${response.status}).`);
}

/**
 * Calls the CareerPilot API with the signed-in user's access token and validates the
 * response against `schema`, so a contract change fails loudly instead of rendering junk.
 */
async function accessToken(): Promise<string> {
  if (!publicConfig.authEnabled) {
    throw new ApiError(
      0,
      "preview_mode",
      "Sign-in is paused in preview mode, so nothing is loaded or saved.",
    );
  }
  const { data } = await getSupabaseBrowserClient().auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new ApiError(401, "unauthenticated", "You are not signed in.");
  return token;
}

/**
 * Multipart upload with progress events (fetch cannot report upload progress, XHR can).
 */
export async function apiUpload<T>(
  path: string,
  schema: z.ZodType<T>,
  form: FormData,
  onProgress?: (fraction: number) => void,
): Promise<T> {
  const token = await accessToken();
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${publicConfig.apiBaseUrl}${path}`);
    xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.setRequestHeader("Accept", "application/json");
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(event.loaded / event.total);
    };
    xhr.onerror = () =>
      reject(new ApiError(0, "network_error", "Could not reach the CareerPilot API."));
    xhr.onload = () => {
      const response = new Response(xhr.responseText, { status: xhr.status });
      if (xhr.status < 200 || xhr.status >= 300) {
        void toApiError(response).then(reject);
        return;
      }
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        // handled below
      }
      const parsed = schema.safeParse(body);
      if (parsed.success) resolve(parsed.data);
      else
        reject(
          new ApiError(xhr.status, "invalid_response", "The API sent an unexpected response."),
        );
    };
    xhr.send(form);
  });
}

export async function apiFetch<T>(
  path: string,
  schema: z.ZodType<T>,
  init?: RequestInit,
): Promise<T> {
  const token = await accessToken();

  let response: Response;
  try {
    response = await fetch(`${publicConfig.apiBaseUrl}${path}`, {
      ...init,
      headers: { Accept: "application/json", ...init?.headers, Authorization: `Bearer ${token}` },
    });
  } catch {
    throw new ApiError(0, "network_error", "Could not reach the CareerPilot API.");
  }
  if (!response.ok) throw await toApiError(response);

  const parsed = schema.safeParse(response.status === 204 ? null : await response.json());
  if (!parsed.success) {
    throw new ApiError(response.status, "invalid_response", "The API sent an unexpected response.");
  }
  return parsed.data;
}

type Method = "POST" | "PUT" | "PATCH" | "DELETE";

/** JSON request helper for writes. */
export function apiSend<T>(path: string, schema: z.ZodType<T>, method: Method, body?: unknown) {
  return apiFetch(path, schema, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

/** Builds a query string, skipping empty values. */
export function query(params: Record<string, string | number | boolean | undefined | null>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

/** A user-facing message for any error thrown by the API helpers. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return "Something went wrong. Try again.";
}

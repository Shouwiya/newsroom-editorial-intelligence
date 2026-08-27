import type { ApiCollection } from "@/lib/types";
import { adaptApiPayload } from "@/lib/adapters";
import { cache } from "react";

export interface ApiFailure {
  code: string;
  message: string;
  status: number;
  correlationId?: string;
  fieldErrors?: Record<string, string[]>;
}

export type ApiResult<T> =
  | {
      ok: true;
      data: T;
      status: number;
      correlationId?: string;
    }
  | {
      ok: false;
      error: ApiFailure;
      status: number;
    };

type QueryValue = string | number | boolean | null | undefined;

interface ErrorPayload {
  error?: {
    code?: string;
    message?: string;
    correlation_id?: string;
    correlationId?: string;
    field_errors?: Record<string, string[]>;
  };
  code?: string;
  detail?: string | Array<{ loc?: Array<string | number>; msg?: string }>;
  message?: string;
  correlation_id?: string;
}

function baseUrl(): string {
  const configured =
    typeof window === "undefined"
      ? process.env.API_INTERNAL_URL ?? process.env.NEXT_PUBLIC_API_BASE_URL
      : process.env.NEXT_PUBLIC_API_BASE_URL;
  return (configured ?? "http://127.0.0.1:8000/api").replace(/\/+$/, "");
}

function makeUrl(path: string, query?: Record<string, QueryValue>): string {
  const url = `${baseUrl()}/${path.replace(/^\/+/, "")}`;
  const entries = Object.entries(query ?? {}).filter(
    ([, value]) => value !== null && value !== undefined && value !== ""
  );
  if (entries.length === 0) return url;
  const search = new URLSearchParams();
  for (const [key, value] of entries) search.set(key, String(value));
  return `${url}?${search.toString()}`;
}

async function forwardedRequestHeaders(): Promise<HeadersInit> {
  if (typeof window !== "undefined") return {};
  try {
    const { cookies, headers } = await import("next/headers");
    const [cookieStore, incomingHeaders] = await Promise.all([cookies(), headers()]);
    const forwarded: Record<string, string> = {};
    const cookieValue = cookieStore.toString();
    const csrfToken = cookieStore.get("gnn_csrf_token")?.value;
    const authorization = incomingHeaders.get("authorization");
    const requestId = incomingHeaders.get("x-request-id");
    if (cookieValue) forwarded.cookie = cookieValue;
    if (csrfToken) forwarded["x-csrf-token"] = csrfToken;
    if (authorization) forwarded.authorization = authorization;
    if (requestId) forwarded["x-request-id"] = requestId;
    return forwarded;
  } catch {
    return {};
  }
}

function humanizeValidation(detail: ErrorPayload["detail"]): {
  message?: string;
  fieldErrors?: Record<string, string[]>;
} {
  if (typeof detail === "string") return { message: detail };
  if (!Array.isArray(detail)) return {};
  const fieldErrors: Record<string, string[]> = {};
  for (const item of detail) {
    const field = item.loc?.slice(1).join(".") || "request";
    fieldErrors[field] = [...(fieldErrors[field] ?? []), item.msg ?? "Invalid value"];
  }
  return { message: "Some submitted fields are invalid.", fieldErrors };
}

function unwrapPayload<T>(payload: unknown): T {
  if (
    payload &&
    typeof payload === "object" &&
    "data" in payload &&
    Object.keys(payload).some((key) => key === "data")
  ) {
    return (payload as { data: T }).data;
  }
  return payload as T;
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit & { query?: Record<string, QueryValue> } = {}
): Promise<ApiResult<T>> {
  const headers = new Headers(await forwardedRequestHeaders());
  new Headers(init.headers).forEach((value, key) => headers.set(key, value));
  headers.set("accept", "application/json");
  if (init.body && !headers.has("content-type")) {
    headers.set("content-type", "application/json");
  }
  if (process.env.NEXT_PUBLIC_DEMO_MODE === "true") {
    headers.set("x-gnn-data-mode", "demo");
  }

  try {
    const response = await fetch(makeUrl(path, init.query), {
      ...init,
      headers,
      credentials: init.credentials ?? "include",
      cache: init.cache ?? "no-store",
      signal: init.signal ?? AbortSignal.timeout(12_000)
    });
    const correlationId =
      response.headers.get("x-correlation-id") ??
      response.headers.get("x-request-id") ??
      undefined;
    const contentType = response.headers.get("content-type") ?? "";
    const payload = contentType.includes("application/json")
      ? ((await response.json()) as unknown)
      : await response.text();

    if (!response.ok) {
      const body = typeof payload === "object" && payload ? (payload as ErrorPayload) : {};
      const validation = humanizeValidation(body.detail);
      return {
        ok: false,
        status: response.status,
        error: {
          status: response.status,
          code:
            body.error?.code ??
            body.code ??
            (response.status === 403 ? "permission_denied" : "api_error"),
          message:
            body.error?.message ??
            body.message ??
            validation.message ??
            (response.status === 403
              ? "Your role does not permit access to this area."
              : "The intelligence service could not complete this request."),
          correlationId:
            body.error?.correlation_id ??
            body.error?.correlationId ??
            body.correlation_id ??
            correlationId,
          fieldErrors: body.error?.field_errors ?? validation.fieldErrors
        }
      };
    }

    return {
      ok: true,
      data: adaptApiPayload(path, unwrapPayload<unknown>(payload)) as T,
      status: response.status,
      correlationId
    };
  } catch (error) {
    const timedOut = error instanceof DOMException && error.name === "TimeoutError";
    return {
      ok: false,
      status: 0,
      error: {
        status: 0,
        code: timedOut ? "api_timeout" : "api_unavailable",
        message: timedOut
          ? "The intelligence service did not respond in time."
          : "The intelligence service is unavailable. No substitute analytics are being shown."
      }
    };
  }
}

function serializeQuery(query?: Record<string, QueryValue>): string {
  return JSON.stringify(
    Object.entries(query ?? {})
      .filter(([, value]) => value !== null && value !== undefined && value !== "")
      .sort(([left], [right]) => left.localeCompare(right))
  );
}

function queryFromSerialized(value: string): Record<string, QueryValue> | undefined {
  const entries = JSON.parse(value) as Array<[string, QueryValue]>;
  return entries.length ? Object.fromEntries(entries) : undefined;
}

// React's server cache is scoped to one render/request. It coalesces identical
// layout/page reads without changing no-store behavior or sharing session data
// between requests.
const cachedServerGet = cache(
  (path: string, serializedQuery: string): Promise<ApiResult<unknown>> =>
    apiRequest<unknown>(path, {
      method: "GET",
      query: queryFromSerialized(serializedQuery)
    })
);

export function apiGet<T>(
  path: string,
  query?: Record<string, QueryValue>
): Promise<ApiResult<T>> {
  if (typeof window !== "undefined") {
    return apiRequest<T>(path, { method: "GET", query });
  }
  return cachedServerGet(path, serializeQuery(query)) as Promise<ApiResult<T>>;
}

export function apiMutation<T>(
  path: string,
  method: "POST" | "PATCH" | "DELETE",
  body?: unknown
): Promise<ApiResult<T>> {
  return apiRequest<T>(path, {
    method,
    body: body === undefined ? undefined : JSON.stringify(body)
  });
}

export function collectionFromPayload<T>(
  payload: ApiCollection<T> | T[] | { results?: T[]; total?: number | null }
): ApiCollection<T> {
  if (Array.isArray(payload)) return { items: payload };
  if ("items" in payload) return payload;
  return { items: payload.results ?? [], total: payload.total };
}

export const isDemoBuild = process.env.NEXT_PUBLIC_DEMO_MODE === "true";

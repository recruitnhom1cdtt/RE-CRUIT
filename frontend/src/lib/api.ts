import type { Role } from "./role";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export type ApiErrorBody = { error: { code: string; message: string; details: Record<string, unknown> } };

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details: Record<string, unknown> = {}) {
    super(message);
  }
}

/** Shared trial password (hosted demo only). Kept in this browser; sent as `X-Access-Key`. */
const ACCESS_KEY = "recruit.accessKey";
export const ACCESS_DENIED_EVENT = "recruit:access-denied";

export function getAccessKey(): string {
  try {
    return window.localStorage.getItem(ACCESS_KEY) ?? "";
  } catch {
    return "";
  }
}

export function setAccessKey(key: string | null) {
  try {
    if (key) window.localStorage.setItem(ACCESS_KEY, key);
    else window.localStorage.removeItem(ACCESS_KEY);
  } catch {
    /* storage unavailable: the gate will ask again */
  }
}

export async function api<T>(path: string, role: Role, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-Role", role);
  const key = typeof window === "undefined" ? "" : getAccessKey();
  if (key) headers.set("X-Access-Key", key);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let body: ApiErrorBody | null = null;
    try {
      body = (await res.json()) as ApiErrorBody;
    } catch {
      /* non-JSON error */
    }
    if (res.status === 401 && body?.error?.code === "access_denied" && typeof window !== "undefined") {
      window.dispatchEvent(new Event(ACCESS_DENIED_EVENT));
    }
    throw new ApiError(res.status, body?.error?.code ?? "http_error", body?.error?.message ?? `Lỗi ${res.status}`, body?.error?.details);
  }
  return (await res.json()) as T;
}

export type Health = {
  status: "ok" | "degraded";
  database: boolean;
  pgvector: string | null;
  gemini_configured: boolean;
  gemini_model: string | null;
  langfuse_configured: boolean;
  langfuse_auth?: "ok" | "unauthorized" | "error" | null;
  access_required?: boolean;
};

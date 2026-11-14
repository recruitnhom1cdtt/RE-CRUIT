import type { Role } from "./role";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export type ApiErrorBody = { error: { code: string; message: string; details: Record<string, unknown> } };

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details: Record<string, unknown> = {}) {
    super(message);
  }
}

export async function api<T>(path: string, role: Role, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-Role", role);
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
};

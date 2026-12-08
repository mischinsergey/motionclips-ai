import { readTokens, writeTokens } from "./storage";
import type { TokenPair } from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
export const API_ROOT = `${API_BASE.replace(/\/$/, "")}/api/v1`;

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details?: Record<string, unknown>;

  constructor(status: number, code: string, message: string, details?: Record<string, unknown>) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  token?: string | null;
  signal?: AbortSignal;
  raw?: boolean;
}

async function parseError(response: Response): Promise<ApiError> {
  try {
    const payload = await response.json();
    const error = payload?.error;
    if (error?.code) {
      return new ApiError(
        response.status,
        String(error.code),
        String(error.message ?? "Request failed"),
        error.details,
      );
    }
  } catch {
    // тело не JSON — используем статус
  }
  return new ApiError(response.status, "http_error", `Request failed (${response.status})`);
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, token, signal } = options;
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const active = token === undefined ? readTokens()?.access_token : token;
  if (active) headers.Authorization = `Bearer ${active}`;

  const response = await fetch(`${API_ROOT}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  });

  if (!response.ok) throw await parseError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Обновляет пару токенов; при неудаче очищает сессию. */
export async function refreshSession(): Promise<TokenPair | null> {
  const tokens = readTokens();
  if (!tokens?.refresh_token) return null;
  try {
    const next = await request<TokenPair>("/auth/refresh", {
      method: "POST",
      body: { refresh_token: tokens.refresh_token },
      token: null,
    });
    writeTokens(next);
    return next;
  } catch {
    writeTokens(null);
    return null;
  }
}

/** Загружает одну часть файла напрямую по адресу из плана загрузки. */
export async function uploadPart(
  target: string,
  chunk: Blob,
  token: string,
  onProgress?: (loaded: number) => void,
): Promise<void> {
  const url = target.startsWith("http") ? target : `${API_BASE.replace(/\/$/, "")}${target}`;
  const response = await fetch(url, {
    method: "PUT",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/octet-stream" },
    body: chunk,
  });
  if (!response.ok) {
    const error = await parseError(response);
    throw error;
  }
  onProgress?.(chunk.size);
}

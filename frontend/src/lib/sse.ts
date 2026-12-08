import { API_ROOT } from "./api";
import type { JobProgress } from "./types";

interface StreamOptions {
  token: string;
  onProgress: (progress: JobProgress) => void;
  signal?: AbortSignal;
}

/**
 * Читает поток событий прогресса задания.
 *
 * EventSource не умеет отправлять заголовок Authorization, поэтому используем fetch
 * и разбираем SSE-формат вручную: `data: {...}` до пустой строки.
 */
export async function streamJobProgress(
  jobId: string,
  { token, onProgress, signal }: StreamOptions,
): Promise<void> {
  const response = await fetch(`${API_ROOT}/jobs/${jobId}/events`, {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  });
  if (!response.ok || !response.body) {
    throw new Error(`Stream failed with ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let separator = buffer.indexOf("\n\n");
    while (separator !== -1) {
      const rawEvent = buffer.slice(0, separator);
      buffer = buffer.slice(separator + 2);
      separator = buffer.indexOf("\n\n");

      if (rawEvent.includes("event: end")) return;
      const dataLine = rawEvent
        .split("\n")
        .find((line) => line.startsWith("data: "));
      if (!dataLine) continue;

      const payload = dataLine.slice(6).trim();
      if (!payload || payload === "{}") continue;
      try {
        const parsed = JSON.parse(payload) as JobProgress;
        if (parsed.status) onProgress(parsed);
      } catch {
        // Частичный кадр — просто пропускаем, следующий будет полным.
      }
    }
  }
}

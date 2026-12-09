"use client";

import { useEffect } from "react";

/**
 * Экран ошибки: показывает текст исключения, чтобы клиентский сбой можно было
 * диагностировать без консоли браузера.
 */
export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("app error", error);
  }, [error]);

  return (
    <div className="mx-auto flex min-h-screen max-w-2xl flex-col justify-center px-6">
      <h1 className="text-2xl font-semibold tracking-tight">Что-то сломалось на странице</h1>
      <p className="mt-2 text-sm text-muted">
        Пришлите текст ниже — по нему видно, какой компонент упал.
      </p>
      <pre className="mt-5 overflow-auto rounded-xl border border-white/10 bg-surface/60 p-4 text-xs text-danger">
        {error.message || "Нет сообщения"}
        {error.digest ? `\n\ndigest: ${error.digest}` : ""}
        {error.stack ? `\n\n${error.stack.split("\n").slice(0, 6).join("\n")}` : ""}
      </pre>
      <div className="mt-5 flex gap-3">
        <button
          type="button"
          onClick={reset}
          className="rounded-xl bg-white px-4 py-2 text-sm font-medium text-canvas"
        >
          Попробовать снова
        </button>
        <a
          href="/login"
          className="rounded-xl border border-white/12 px-4 py-2 text-sm text-ink"
        >
          На вход
        </a>
      </div>
    </div>
  );
}

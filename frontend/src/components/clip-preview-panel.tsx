"use client";

import { Loader2, Play, Video } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { API_BASE } from "@/lib/api";
import { api } from "@/lib/client";
import { useI18n } from "@/lib/i18n";
import { streamJobProgress } from "@/lib/sse";
import { readTokens } from "@/lib/storage";
import type { ClipCandidate, MotionPreset } from "@/lib/types";

const MODES = [
  { value: "center", key: "preview.mode.center" },
  { value: "manual", key: "preview.mode.manual" },
  { value: "face_follow", key: "preview.mode.face" },
] as const;

/** Вертикальное превью клипа: рендер в фоне и проигрывание результата. */
export function ClipPreviewPanel({
  clip,
  onReload,
}: {
  clip: ClipCandidate;
  onReload: () => void;
}) {
  const { t } = useI18n();
  const [mode, setMode] = useState<string>(clip.crop_mode);
  const [offset, setOffset] = useState<number>(clip.crop_offset ?? 0.5);
  const [rendering, setRendering] = useState(false);
  const [progress, setProgress] = useState(0);
  const [source, setSource] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(clip.preview_error);
  const [visible, setVisible] = useState(false);

  const loadUrl = useCallback(async () => {
    try {
      const granted = await api.clips.previewUrl(clip.id);
      setSource(granted.url.startsWith("http") ? granted.url : `${API_BASE}${granted.url}`);
    } catch (caught) {
      setSource(null);
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    }
  }, [clip.id, t]);

  useEffect(() => {
    setError(clip.preview_error);
    if (clip.preview_status === "ready" && !source) void loadUrl();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clip.preview_status, clip.preview_error]);

  async function render() {
    const tokens = readTokens();
    if (!tokens) {
      setError(t("error.unauthorized"));
      return;
    }
    setRendering(true);
    setError(null);
    setProgress(0);
    try {
      const job = await api.clips.renderPreview(clip.id, {
        crop_mode: mode,
        crop_offset: offset,
      });
      await streamJobProgress(job.id, {
        token: tokens.access_token,
        onProgress: (update) => setProgress(update.progress),
      });
      const finished = await api.jobs.get(job.id);
      if (finished.status === "succeeded") {
        setSource(null);
        setVisible(true);
        onReload();
      } else {
        setError(finished.user_safe_error_message ?? t("preview.failed"));
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setRendering(false);
    }
  }

  const ready = clip.preview_status === "ready";

  return (
    <div className="mt-3 rounded-lg border border-line/70 bg-canvas/60 p-3">
      <div className="flex flex-wrap items-end gap-2">
        <label className="text-[11px] text-muted">
          {t("preview.mode")}
          <select
            value={mode}
            onChange={(event) => setMode(event.target.value)}
            className="mt-1 block h-8 rounded-lg border border-line bg-surface px-2 text-xs text-ink"
          >
            {MODES.map((option) => (
              <option key={option.value} value={option.value}>
                {t(option.key)}
              </option>
            ))}
          </select>
        </label>

        {mode === "manual" && (
          <label className="text-[11px] text-muted">
            {t("preview.offset")}
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={offset}
              onChange={(event) => setOffset(Number(event.target.value))}
              className="mt-2 block w-32 accent-[#F97316]"
            />
          </label>
        )}

        <Button size="sm" onClick={() => void render()} disabled={rendering}>
          {rendering ? (
            <>
              <Loader2 size={13} className="animate-spin" />
              {t("preview.rendering")} {progress}%
            </>
          ) : (
            <>
              <Video size={13} />
              {t("preview.render")}
            </>
          )}
        </Button>

        {ready && source && (
          <Button size="sm" variant="outline" onClick={() => setVisible((current) => !current)}>
            <Play size={13} />
            {visible ? t("preview.hide") : t("preview.show")}
          </Button>
        )}

        {ready && clip.preview_width && (
          <span className="text-[11px] text-muted/70">
            {clip.preview_width}×{clip.preview_height} ·{" "}
            {String((clip.reframe as { mode?: string })?.mode ?? clip.crop_mode)}
          </span>
        )}
      </div>

      {error && <p className="mt-2 text-[11px] text-danger">{error}</p>}

      {visible && source && (
        <video
          src={source}
          controls
          preload="metadata"
          aria-label={t("preview.vertical")}
          className="mt-3 mx-auto max-h-[420px] rounded-lg bg-black"
        />
      )}
    </div>
  );
}

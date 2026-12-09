"use client";

import { Loader2, Palette, Play, Scissors, Video } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { CaptionStyleEditor, DEFAULT_LOOK, lookPayload } from "@/components/caption-style-editor";
import { Button } from "@/components/ui/button";
import { API_BASE } from "@/lib/api";
import { api } from "@/lib/client";
import { useI18n } from "@/lib/i18n";
import { streamJobProgress } from "@/lib/sse";
import { readTokens } from "@/lib/storage";
import type { CaptionLook, ClipCandidate, EditPace } from "@/lib/types";

const MODES = [
  { value: "center", key: "preview.mode.center" },
  { value: "manual", key: "preview.mode.manual" },
  { value: "face_follow", key: "preview.mode.face" },
] as const;

const PACES: { value: EditPace; key: string }[] = [
  { value: "natural", key: "edit.pace.natural" },
  { value: "tight", key: "edit.pace.tight" },
  { value: "off", key: "edit.pace.off" },
];

const STYLES = [
  { value: "bold_creator", label: "Bold Creator" },
  { value: "product_motion", label: "Clean Pop" },
  { value: "business_explainer", label: "Business Explainer" },
  { value: "premium_editorial", label: "Premium Editorial" },
];

const whereOf = (y: number) => (y < 0.35 ? "top" : y < 0.6 ? "middle" : "bottom");

const seconds = (ms: number | undefined) => ((ms ?? 0) / 1000).toFixed(1);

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
  const [style, setStyle] = useState<string>(clip.motion_preset || "");
  const [pace, setPace] = useState<EditPace>(clip.edit?.settings.pace ?? "natural");
  const [fillers, setFillers] = useState<boolean>(clip.edit?.settings.remove_fillers ?? true);
  const [zooms, setZooms] = useState<boolean>(clip.edit?.settings.zooms ?? true);
  const [captions, setCaptions] = useState<boolean>(clip.captions_enabled ?? true);
  const [look, setLook] = useState<CaptionLook>({ ...DEFAULT_LOOK, ...(clip.edit?.look ?? {}) });
  const [lookOpen, setLookOpen] = useState(false);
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
        motion_preset: style || undefined,
        captions,
        pace,
        remove_fillers: fillers,
        zooms,
        look: lookPayload(look),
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
  const last = clip.edit?.last ?? {};
  const selectClass =
    "mt-1 block h-8 rounded-lg border border-line bg-surface px-2 text-xs text-ink";

  return (
    <div className="mt-3 rounded-lg border border-line/70 bg-canvas/60 p-3">
      <div className="flex flex-wrap items-end gap-2">
        <label className="text-[11px] text-muted">
          {t("preview.mode")}
          <select
            value={mode}
            onChange={(event) => setMode(event.target.value)}
            className={selectClass}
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

        <label className="text-[11px] text-muted">
          {t("preview.preset")}
          <select
            value={style}
            onChange={(event) => setStyle(event.target.value)}
            className={selectClass}
          >
            <option value="">{t("edit.style.brand")}</option>
            {STYLES.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <label className="text-[11px] text-muted">
          {t("edit.pace")}
          <select
            value={pace}
            onChange={(event) => setPace(event.target.value as EditPace)}
            className={selectClass}
          >
            {PACES.map((option) => (
              <option key={option.value} value={option.value}>
                {t(option.key)}
              </option>
            ))}
          </select>
        </label>

        <div className="flex flex-col gap-1 pb-0.5 text-[11px] text-muted">
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={fillers}
              disabled={pace === "off"}
              onChange={(event) => setFillers(event.target.checked)}
              className="accent-[#F97316]"
            />
            {t("edit.fillers")}
          </label>
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={zooms}
              onChange={(event) => setZooms(event.target.checked)}
              className="accent-[#F97316]"
            />
            {t("edit.zooms")}
          </label>
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={captions}
              onChange={(event) => setCaptions(event.target.checked)}
              className="accent-[#F97316]"
            />
            {t("preview.captions")}
          </label>
        </div>

        <Button size="sm" variant="secondary" onClick={() => setLookOpen((current) => !current)}>
          <Palette size={13} />
          {t("look.title")}
        </Button>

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

      {lookOpen && (
        <CaptionStyleEditor look={look} preset={style || clip.motion_preset || "bold_creator"} onChange={setLook} />
      )}

      {ready && last.duration_ms !== undefined && (
        <p className="mt-2 flex items-center gap-1.5 text-[11px] text-muted">
          <Scissors size={12} className="text-accent" />
          {t("edit.summary")
            .replace("{from}", seconds(last.source_ms))
            .replace("{to}", seconds(last.duration_ms))
            .replace("{cuts}", String(last.cuts ?? 0))}
          {last.layout && last.layout.faces.length > 0 && (
            <span className="text-muted/80">
              {" · "}
              {t("look.placed").replace("{where}", t(`look.where.${whereOf(last.layout.caption_y)}`))}
            </span>
          )}
        </p>
      )}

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

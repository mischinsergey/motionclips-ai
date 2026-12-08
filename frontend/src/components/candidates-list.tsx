"use client";

import { Check, Eye, RotateCcw, Save, Trash2, X } from "lucide-react";
import { useState } from "react";

import { ClipPreviewPanel } from "@/components/clip-preview-panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/client";
import { formatDuration, formatTimecode } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { ClipCandidate } from "@/lib/types";

function scoreTone(score: number): "positive" | "accent" | "neutral" {
  if (score >= 80) return "positive";
  if (score >= 60) return "accent";
  return "neutral";
}

interface Props {
  clips: ClipCandidate[];
  selected: Set<string>;
  onToggleSelect: (clipId: string) => void;
  onChange: (clip: ClipCandidate) => void;
  onReload: () => void;
  onPreview: (clip: ClipCandidate) => void;
}

export function CandidatesList({
  clips,
  selected,
  onToggleSelect,
  onChange,
  onReload,
  onPreview,
}: Props) {
  const { t } = useI18n();
  const [busy, setBusy] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [bounds, setBounds] = useState<{ start: string; end: string }>({ start: "", end: "" });
  const [boundsError, setBoundsError] = useState<string | null>(null);

  async function setStatus(clip: ClipCandidate, status: ClipCandidate["status"]) {
    setBusy(clip.id);
    try {
      onChange(await api.clips.update(clip.id, { status }));
    } finally {
      setBusy(null);
    }
  }

  async function remove(clip: ClipCandidate) {
    setBusy(clip.id);
    try {
      await api.clips.remove(clip.id);
      onReload();
    } finally {
      setBusy(null);
    }
  }

  async function saveBounds(clip: ClipCandidate) {
    const startMs = Math.round(Number(bounds.start) * 1000);
    const endMs = Math.round(Number(bounds.end) * 1000);
    if (!Number.isFinite(startMs) || !Number.isFinite(endMs) || endMs <= startMs || startMs < 0) {
      setBoundsError(t("project.bounds.invalid"));
      return;
    }
    setBusy(clip.id);
    setBoundsError(null);
    try {
      const updated = await api.clips.update(clip.id, { start_ms: startMs, end_ms: endMs });
      onChange(updated);
      setEditing(null);
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>{t("project.candidates.title")}</CardTitle>
          <CardDescription>
            {clips.length > 0
              ? `${clips.length} · ${t("project.candidates.scoreNote")}`
              : t("project.candidates.empty")}
          </CardDescription>
        </div>
        {selected.size > 0 && (
          <Badge tone="accent">
            {selected.size} {t("project.batch.selected")}
          </Badge>
        )}
      </CardHeader>

      <div className="space-y-3">
        {clips.map((clip) => {
          const isEditing = editing === clip.id;
          return (
            <article
              key={clip.id}
              className="rounded-xl border border-line/70 bg-elevated/40 p-4 transition-colors hover:border-line"
            >
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="checkbox"
                  checked={selected.has(clip.id)}
                  onChange={() => onToggleSelect(clip.id)}
                  aria-label={clip.title}
                  className="h-3.5 w-3.5 accent-[#F97316]"
                />
                <span className="text-[11px] tabular-nums text-muted/80">
                  {formatTimecode(clip.start_ms)} – {formatTimecode(clip.end_ms)}
                </span>
                <Badge tone="outline">{clip.clip_type}</Badge>
                <Badge tone={scoreTone(clip.editorial_score)}>
                  {t("project.candidates.score")}: {clip.editorial_score}
                </Badge>
                {clip.is_manual && <Badge tone="neutral">{t("project.candidates.manual")}</Badge>}
                {clip.status === "accepted" && <Badge tone="positive">accepted</Badge>}
                {clip.status === "rejected" && <Badge tone="danger">rejected</Badge>}
                <button
                  type="button"
                  className="ml-auto flex items-center gap-1 text-[11px] text-muted hover:text-ink"
                  onClick={() => onPreview(clip)}
                >
                  <Eye size={12} />
                  {formatDuration(clip.duration_ms)}
                </button>
              </div>

              <h3 className="mt-2 text-sm font-semibold text-ink">{clip.title}</h3>
              {clip.hook && <p className="mt-1 text-xs italic text-accent-soft">{clip.hook}</p>}
              <p className="mt-2 line-clamp-3 text-sm text-ink/80">{clip.transcript_snapshot}</p>

              {clip.explanation && (
                <p className="mt-2 text-[11px] text-muted/70">
                  {t("project.candidates.explanation")}: {clip.explanation}
                </p>
              )}

              {clip.warnings.length > 0 && (
                <ul className="mt-2 space-y-1">
                  {clip.warnings.map((warning) => (
                    <li key={warning.code} className="text-[11px] text-accent-soft">
                      {t("project.candidates.warnings")}: {warning.message}
                    </li>
                  ))}
                </ul>
              )}

              {isEditing && (
                <div className="mt-3 rounded-lg border border-line/70 bg-canvas/60 p-3">
                  <p className="text-[11px] font-medium uppercase tracking-wide text-muted">
                    {t("project.bounds.title")}
                  </p>
                  <div className="mt-2 flex flex-wrap items-end gap-2">
                    <label className="text-[11px] text-muted">
                      {t("project.bounds.start")}
                      <Input
                        type="number"
                        step="0.1"
                        min="0"
                        value={bounds.start}
                        onChange={(event) =>
                          setBounds((current) => ({ ...current, start: event.target.value }))
                        }
                        className="mt-1 h-8 w-24 text-xs"
                      />
                    </label>
                    <label className="text-[11px] text-muted">
                      {t("project.bounds.end")}
                      <Input
                        type="number"
                        step="0.1"
                        min="0"
                        value={bounds.end}
                        onChange={(event) =>
                          setBounds((current) => ({ ...current, end: event.target.value }))
                        }
                        className="mt-1 h-8 w-24 text-xs"
                      />
                    </label>
                    <Button size="sm" disabled={busy === clip.id} onClick={() => void saveBounds(clip)}>
                      <Save size={13} />
                      {t("project.bounds.save")}
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>
                      {t("common.cancel")}
                    </Button>
                  </div>
                  {boundsError && <p className="mt-2 text-[11px] text-danger">{boundsError}</p>}
                </div>
              )}

              <div className="mt-3 flex flex-wrap items-center gap-2">
                {clip.status !== "accepted" && (
                  <Button
                    size="sm"
                    disabled={busy === clip.id}
                    onClick={() => void setStatus(clip, "accepted")}
                  >
                    <Check size={14} />
                    {t("project.candidates.accept")}
                  </Button>
                )}
                {clip.status !== "rejected" && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={busy === clip.id}
                    onClick={() => void setStatus(clip, "rejected")}
                  >
                    <X size={14} />
                    {t("project.candidates.reject")}
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setEditing(isEditing ? null : clip.id);
                    setBounds({
                      start: (clip.start_ms / 1000).toFixed(1),
                      end: (clip.end_ms / 1000).toFixed(1),
                    });
                    setBoundsError(null);
                  }}
                >
                  {t("project.bounds.title")}
                </Button>
                {clip.status !== "proposed" && (
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={busy === clip.id}
                    onClick={() => void setStatus(clip, "proposed")}
                  >
                    <RotateCcw size={14} />
                    {t("project.candidates.restore")}
                  </Button>
                )}
                <Button
                  size="icon"
                  variant="ghost"
                  className="ml-auto"
                  aria-label={t("common.delete")}
                  disabled={busy === clip.id}
                  onClick={() => void remove(clip)}
                >
                  <Trash2 size={14} />
                </Button>
              </div>
            </article>
          );
        })}
      </div>
    </Card>
  );
}

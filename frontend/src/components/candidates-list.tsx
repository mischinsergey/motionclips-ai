"use client";

import { Check, RotateCcw, Trash2, X } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/client";
import { formatTimecode } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { ClipCandidate } from "@/lib/types";

function scoreTone(score: number): "positive" | "accent" | "neutral" {
  if (score >= 80) return "positive";
  if (score >= 60) return "accent";
  return "neutral";
}

export function CandidatesList({
  projectId,
  clips,
  onChange,
  onReload,
}: {
  projectId: string;
  clips: ClipCandidate[];
  onChange: (clip: ClipCandidate) => void;
  onReload: () => void;
}) {
  const { t } = useI18n();
  const [busy, setBusy] = useState<string | null>(null);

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
      </CardHeader>

      <div className="space-y-3">
        {clips.map((clip) => (
          <article
            key={clip.id}
            className="rounded-xl border border-line/70 bg-elevated/40 p-4 transition-colors hover:border-line"
          >
            <div className="flex flex-wrap items-center gap-2">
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
        ))}
      </div>
    </Card>
  );
}

"use client";

import { Clapperboard, Loader2, Pencil, Save, Sparkles } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/client";
import { formatDuration } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { AdConcept, Storyboard } from "@/lib/types";

/** Рекламный цикл: бриф → концепции → storyboard → рендер (ТЗ §6.3–§6.6). */
export function AdCycle({ productId, usableClaims }: { productId: string; usableClaims: number }) {
  const { t } = useI18n();
  const [concepts, setConcepts] = useState<AdConcept[]>([]);
  const [boards, setBoards] = useState<Record<string, Storyboard>>({});
  const [rendered, setRendered] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function buildConcepts() {
    setBusy("concepts");
    setError(null);
    try {
      const brief = await api.ads.createBrief(productId, {
        duration_seconds: 30,
        cta: t("ad.cta"),
        objective: "conversion",
        platform: "tiktok",
      });
      setConcepts(await api.ads.concepts(productId, brief.id));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setBusy(null);
    }
  }

  async function makeStoryboard(concept: AdConcept) {
    setBusy(`board-${concept.id}`);
    try {
      const board = await api.ads.storyboard(concept.id);
      setBoards((current) => ({ ...current, [concept.id]: board }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setBusy(null);
    }
  }

  async function saveScript(concept: AdConcept) {
    setBusy(`save-${concept.id}`);
    try {
      const updated = await api.ads.updateConcept(concept.id, { script: draft });
      setConcepts((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setEditing(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setBusy(null);
    }
  }

  async function render(concept: AdConcept) {
    setBusy(`render-${concept.id}`);
    try {
      const job = await api.ads.render(concept.id);
      setRendered((current) => ({ ...current, [concept.id]: job.status }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>{t("ad.title")}</CardTitle>
          <CardDescription>
            {usableClaims > 0
              ? `${t("ad.subtitle")} · ${usableClaims} ${t("products.usable")}`
              : t("ad.noClaims")}
          </CardDescription>
        </div>
        <Button size="sm" disabled={busy === "concepts"} onClick={() => void buildConcepts()}>
          {busy === "concepts" ? (
            <Loader2 size={13} className="animate-spin" />
          ) : (
            <Sparkles size={13} />
          )}
          {t("ad.generate")}
        </Button>
      </CardHeader>

      {error && <p className="mb-2 text-xs text-danger">{error}</p>}

      <ul className="space-y-2">
        {concepts.map((concept) => {
          const board = boards[concept.id];
          return (
            <li
              key={concept.id}
              className="rounded-lg border border-line/70 bg-elevated/40 px-3 py-2"
            >
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="outline">{concept.concept_type}</Badge>
                <span className="text-sm font-medium text-ink">{concept.title}</span>
                {concept.used_claim_ids.length === 0 && (
                  <Badge tone="accent">{t("ad.noApprovedClaims")}</Badge>
                )}
              </div>
              <p className="mt-1 text-xs italic text-accent-soft">{concept.hook}</p>
              <p className="mt-1 whitespace-pre-line text-xs text-ink/80">{concept.script}</p>

              {board && (
                <div className="mt-2 rounded-md bg-canvas/60 px-2 py-1 text-[11px] text-muted">
                  {board.scenes.length} {t("ad.scenes")} ·{" "}
                  {formatDuration(board.total_duration_ms)}
                </div>
              )}

              <div className="mt-2 flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={busy === `board-${concept.id}`}
                  onClick={() => void makeStoryboard(concept)}
                >
                  <Clapperboard size={13} />
                  {t("ad.storyboard")}
                </Button>
                <Button
                  size="sm"
                  disabled={!board || busy === `render-${concept.id}`}
                  onClick={() => void render(concept)}
                >
                  <Sparkles size={13} />
                  {t("ad.render")}
                </Button>
                {rendered[concept.id] && (
                  <span className="self-center text-[11px] text-muted">
                    {t("ad.renderQueued")}
                  </span>
                )}
              </div>
            </li>
          );
        })}
        {concepts.length === 0 && (
          <li className="py-2 text-sm text-muted">{t("ad.empty")}</li>
        )}
      </ul>
    </Card>
  );
}

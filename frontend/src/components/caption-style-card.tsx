"use client";

import { Check, Loader2, Palette, RotateCcw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { CaptionStyleEditor, DEFAULT_LOOK, lookPayload } from "@/components/caption-style-editor";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/client";
import { useI18n } from "@/lib/i18n";
import type { CaptionLook, ClipCandidate } from "@/lib/types";

const STYLES = [
  { value: "bold_creator", label: "Bold Creator" },
  { value: "product_motion", label: "Clean Pop" },
  { value: "business_explainer", label: "Business Explainer" },
  { value: "premium_editorial", label: "Premium Editorial" },
];

const lookOf = (clip: ClipCandidate | undefined): CaptionLook => ({
  ...DEFAULT_LOOK,
  ...(clip?.edit?.look ?? {}),
});

/**
 * Стиль субтитров для нескольких клипов сразу. Выбраны клипы — стиль ложится на них,
 * иначе на все принятые. Состояние живёт здесь; странице нужно только передать клипы,
 * выделение и обработчик сохранения.
 */
export function CaptionStyleCard({
  projectId,
  clips,
  selected,
  onSaved,
}: {
  projectId: string;
  clips: ClipCandidate[];
  selected: Set<string>;
  onSaved: (updated: ClipCandidate[]) => void;
}) {
  const { t } = useI18n();
  const targets = useMemo(
    () =>
      selected.size > 0
        ? clips.filter((clip) => selected.has(clip.id))
        : clips.filter((clip) => clip.status === "accepted"),
    [clips, selected],
  );
  const targetKey = targets.map((clip) => clip.id).join(",");
  const usingSelection = selected.size > 0;

  const [look, setLook] = useState<CaptionLook>(() => lookOf(targets[0]));
  const [preset, setPreset] = useState<string>(targets[0]?.motion_preset || "bold_creator");
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Сменился набор клипов — показываем стиль первого из них, если пользователь ничего не правил.
  useEffect(() => {
    if (dirty) return;
    setLook(lookOf(targets[0]));
    setPreset(targets[0]?.motion_preset || "bold_creator");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [targetKey]);

  const mixed = useMemo(() => {
    const first = JSON.stringify(lookOf(targets[0]));
    return targets.some((clip) => JSON.stringify(lookOf(clip)) !== first);
  }, [targets]);

  function change(next: CaptionLook) {
    setLook(next);
    setDirty(true);
    setMessage(null);
  }

  async function save() {
    if (targets.length === 0) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await api.clips.updateLook(projectId, {
        clip_ids: usingSelection ? targets.map((clip) => clip.id) : [],
        look: lookPayload(look),
        reset: true,
        motion_preset: preset,
      });
      onSaved(updated);
      setDirty(false);
      setMessage(t("styleCard.saved").replace("{n}", String(updated.length)));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>{t("styleCard.title")}</CardTitle>
          <CardDescription>
            {targets.length === 0
              ? t("styleCard.none")
              : t(usingSelection ? "styleCard.forSelected" : "styleCard.forAccepted").replace(
                  "{n}",
                  String(targets.length),
                )}
          </CardDescription>
        </div>
        <Palette size={18} className="text-muted" />
      </CardHeader>

      <label className="block text-[11px] text-muted">
        {t("preview.preset")}
        <select
          value={preset}
          onChange={(event) => {
            setPreset(event.target.value);
            setDirty(true);
            setMessage(null);
          }}
          className="mt-1 block h-8 w-full rounded-lg border border-line bg-surface px-2 text-xs text-ink"
        >
          {STYLES.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </label>

      <CaptionStyleEditor look={look} preset={preset} onChange={change} />

      {mixed && !dirty && <p className="mt-2 text-[11px] text-muted">{t("styleCard.mixed")}</p>}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button size="sm" onClick={() => void save()} disabled={saving || targets.length === 0}>
          {saving ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />}
          {t("styleCard.apply")}
        </Button>
        <Button size="sm" variant="ghost" onClick={() => change({ ...DEFAULT_LOOK })} disabled={saving}>
          <RotateCcw size={13} />
          {t("styleCard.reset")}
        </Button>
        {message && <span className="text-[11px] text-positive">{message}</span>}
      </div>
      {error && <p className="mt-2 text-[11px] text-danger">{error}</p>}
    </Card>
  );
}

"use client";

import { Check, Loader2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/client";
import { useI18n } from "@/lib/i18n";
import type { BrandKit } from "@/lib/types";

const PRESET_NAMES: Record<string, string> = {
  bold_creator: "Bold Creator",
  product_motion: "Clean Pop",
  business_explainer: "Business Explainer",
  premium_editorial: "Premium Editorial",
};
const PRESETS = Object.keys(PRESET_NAMES);

export default function BrandKitPage() {
  const { t } = useI18n();
  const { workspace } = useAuth();
  const [kit, setKit] = useState<BrandKit | null>(null);
  const [name, setName] = useState("");
  const [primary, setPrimary] = useState("#111827");
  const [secondary, setSecondary] = useState("#F9FAFB");
  const [accent, setAccent] = useState("#F97316");
  const [font, setFont] = useState("Inter");
  const [preset, setPreset] = useState(PRESETS[0]);
  const [glossary, setGlossary] = useState("");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const apply = useCallback((loaded: BrandKit) => {
    setKit(loaded);
    setName(loaded.name);
    setPrimary(String(loaded.colors_json.primary ?? "#111827"));
    setSecondary(String(loaded.colors_json.secondary ?? "#F9FAFB"));
    setAccent(String(loaded.colors_json.accent ?? "#F97316"));
    setFont(String(loaded.font_config.family ?? "Inter"));
    setPreset(loaded.motion_preset);
    setGlossary((loaded.glossary ?? []).join("\n"));
  }, []);

  useEffect(() => {
    if (!workspace) return;
    let cancelled = false;
    async function load() {
      try {
        const kits = await api.brandKits.list(workspace!.id);
        if (cancelled) return;
        if (kits.length > 0) apply(kits[0]);
        else {
          const created = await api.brandKits.create(workspace!.id, { name: "Default brand" });
          if (!cancelled) apply(created);
        }
      } catch (caught) {
        if (!cancelled) setError(caught instanceof Error ? caught.message : t("error.generic"));
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [workspace, apply, t]);

  async function save() {
    if (!kit) return;
    setSaving(true);
    setError(null);
    setSaved(false);
    try {
      const updated = await api.brandKits.update(kit.id, {
        name,
        colors: { primary, secondary, accent },
        font_config: { family: font },
        motion_preset: preset,
        glossary: glossary
          .split("\n")
          .map((line) => line.trim())
          .filter(Boolean),
      });
      apply(updated);
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <AppShell>
      <div className="mb-8">
        <h1 className="text-2xl font-semibold tracking-tight">{t("brandKit.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("brandKit.subtitle")}</p>
      </div>

      {error && (
        <div className="mb-6 rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
          {error}
        </div>
      )}

      {!kit ? (
        <div className="skeleton h-64 rounded-xl" />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
          <Card>
            <CardHeader>
              <CardTitle>{t("brandKit.name")}</CardTitle>
            </CardHeader>
            <div className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="brand-name">{t("brandKit.name")}</Label>
                <Input id="brand-name" value={name} onChange={(event) => setName(event.target.value)} />
              </div>

              <div className="grid grid-cols-3 gap-3">
                {[
                  { id: "primary", label: t("brandKit.primary"), value: primary, set: setPrimary },
                  { id: "secondary", label: t("brandKit.secondary"), value: secondary, set: setSecondary },
                  { id: "accent", label: t("brandKit.accent"), value: accent, set: setAccent },
                ].map((colour) => (
                  <div key={colour.id} className="space-y-1.5">
                    <Label htmlFor={colour.id}>{colour.label}</Label>
                    <div className="flex items-center gap-2">
                      <input
                        id={colour.id}
                        type="color"
                        value={colour.value}
                        onChange={(event) => colour.set(event.target.value)}
                        className="h-10 w-10 cursor-pointer rounded-lg border border-line bg-surface"
                      />
                      <Input
                        value={colour.value}
                        onChange={(event) => colour.set(event.target.value)}
                        className="h-10 font-mono text-xs"
                      />
                    </div>
                  </div>
                ))}
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="font">{t("brandKit.font")}</Label>
                  <Input id="font" value={font} onChange={(event) => setFont(event.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="preset">{t("brandKit.motionPreset")}</Label>
                  <select
                    id="preset"
                    value={preset}
                    onChange={(event) => setPreset(event.target.value)}
                    className="h-10 w-full rounded-lg border border-line bg-surface px-3 text-sm text-ink"
                  >
                    {PRESETS.map((value) => (
                      <option key={value} value={value}>
                        {PRESET_NAMES[value]}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="glossary">{t("brandKit.glossary")}</Label>
                <Textarea
                  id="glossary"
                  rows={4}
                  value={glossary}
                  onChange={(event) => setGlossary(event.target.value)}
                />
                <p className="text-[11px] text-muted/70">{t("brandKit.glossaryHint")}</p>
              </div>

              <div className="flex items-center gap-3">
                <Button onClick={() => void save()} disabled={saving}>
                  {saving ? <Loader2 size={15} className="animate-spin" /> : <Check size={15} />}
                  {t("common.save")}
                </Button>
                {saved && <span className="text-xs text-positive">{t("brandKit.saved")}</span>}
              </div>
            </div>
          </Card>

          <Card>
            <CardHeader>
              <CardDescription>{t("brandKit.subtitle")}</CardDescription>
            </CardHeader>
            <div className="rounded-xl p-6" style={{ background: secondary, color: primary }}>
              <p className="text-xs uppercase tracking-[0.2em]" style={{ color: accent }}>
                {PRESET_NAMES[preset] ?? preset}
              </p>
              <p className="mt-2 text-xl font-semibold" style={{ fontFamily: font }}>
                {name || "Brand"}
              </p>
              <span
                className="mt-4 inline-flex rounded-full px-3 py-1 text-xs font-medium text-white"
                style={{ background: accent }}
              >
                CTA
              </span>
            </div>
            <ul className="mt-4 space-y-1 text-xs text-muted">
              <li>primary: {primary}</li>
              <li>secondary: {secondary}</li>
              <li>accent: {accent}</li>
            </ul>
          </Card>
        </div>
      )}
    </AppShell>
  );
}

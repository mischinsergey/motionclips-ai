"use client";

import { RotateCcw } from "lucide-react";

import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type {
  CaptionAnimation,
  CaptionFont,
  CaptionHighlight,
  CaptionLook,
  CaptionPosition,
  CaptionSize,
} from "@/lib/types";

/** Значения стилей по умолчанию: то, что получится, если поле оставить «как в стиле». */
export const PRESET_LOOK: Record<
  string,
  { text: string; accent: string; style: CaptionAnimation; highlight: CaptionHighlight; font: CaptionFont; uppercase: boolean }
> = {
  bold_creator: { text: "#FFFFFF", accent: "#F97316", style: "pop", highlight: "box", font: "black", uppercase: true },
  product_motion: { text: "#FFFFFF", accent: "#22C55E", style: "karaoke", highlight: "box", font: "black", uppercase: false },
  business_explainer: { text: "#FFFFFF", accent: "#38BDF8", style: "karaoke", highlight: "color", font: "clean", uppercase: false },
  premium_editorial: { text: "#F5F5F4", accent: "#D6B98C", style: "fade", highlight: "color", font: "serif", uppercase: false },
};

export const DEFAULT_LOOK: CaptionLook = {
  style: null,
  highlight: null,
  text_color: null,
  accent_color: null,
  font: null,
  size: "m",
  uppercase: null,
  position: "auto",
  callouts: true,
  hook: false,
};

const FONT_CSS: Record<CaptionFont, { family: string; weight: number }> = {
  black: { family: '"Segoe UI Black", "Arial Black", Arial, sans-serif', weight: 900 },
  impact: { family: 'Impact, "Arial Narrow Bold", "Arial Black", sans-serif', weight: 400 },
  clean: { family: '"Segoe UI Semibold", "Segoe UI", Inter, Arial, sans-serif', weight: 700 },
  serif: { family: 'Georgia, "Times New Roman", serif', weight: 700 },
  mono: { family: 'Consolas, "Courier New", monospace', weight: 700 },
};

const POSITIONS: CaptionPosition[] = ["auto", "top", "middle", "bottom"];
const ANIMATIONS: CaptionAnimation[] = ["pop", "karaoke", "fade"];
const HIGHLIGHTS: CaptionHighlight[] = ["box", "color", "none"];
const FONTS: CaptionFont[] = ["black", "impact", "clean", "serif", "mono"];
const SIZES: CaptionSize[] = ["s", "m", "l"];
const SWATCHES = ["#FFFFFF", "#FDE047", "#F97316", "#22C55E", "#38BDF8", "#A78BFA", "#F43F5E", "#111827"];
const POSITION_Y: Record<CaptionPosition, number> = { auto: 0.68, top: 0.2, middle: 0.5, bottom: 0.7 };

const selectClass = "mt-1 block h-8 w-full rounded-lg border border-line bg-surface px-2 text-xs text-ink";

function ColorField({
  label,
  value,
  fallback,
  onChange,
}: {
  label: string;
  value: string | null;
  fallback: string;
  onChange: (value: string | null) => void;
}) {
  const { t } = useI18n();
  const current = value ?? fallback;
  return (
    <div className="text-[11px] text-muted">
      <div className="flex items-center justify-between">
        <span>{label}</span>
        {value && (
          <button
            type="button"
            onClick={() => onChange(null)}
            className="inline-flex items-center gap-1 text-[10px] text-muted/80 hover:text-ink"
          >
            <RotateCcw size={10} />
            {t("look.reset")}
          </button>
        )}
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-1.5">
        {SWATCHES.map((swatch) => (
          <button
            key={swatch}
            type="button"
            aria-label={swatch}
            onClick={() => onChange(swatch)}
            className={cn(
              "h-6 w-6 rounded-full border transition-transform hover:scale-110",
              current.toUpperCase() === swatch ? "border-white ring-2 ring-white/40" : "border-white/20",
            )}
            style={{ background: swatch }}
          />
        ))}
        <input
          type="color"
          value={current}
          onChange={(event) => onChange(event.target.value.toUpperCase())}
          className="h-6 w-8 cursor-pointer rounded border border-line bg-surface"
        />
      </div>
    </div>
  );
}

/** Редактор вида субтитров и плашек с живым образцом. */
export function CaptionStyleEditor({
  look,
  preset,
  onChange,
}: {
  look: CaptionLook;
  preset: string;
  onChange: (look: CaptionLook) => void;
}) {
  const { t } = useI18n();
  const base = PRESET_LOOK[preset] ?? PRESET_LOOK.bold_creator;
  const set = <K extends keyof CaptionLook>(key: K, value: CaptionLook[K]) => onChange({ ...look, [key]: value });

  const text = look.text_color ?? base.text;
  const accent = look.accent_color ?? base.accent;
  const highlight = look.highlight ?? base.highlight;
  const font = FONT_CSS[look.font ?? base.font];
  const uppercase = look.uppercase ?? base.uppercase;
  const size = { s: 13, m: 16, l: 19 }[look.size];
  const words = [t("look.sample1"), t("look.sample2"), t("look.sample3")];
  const sampleY = POSITION_Y[look.position];

  return (
    <div className="mt-3 grid gap-4 rounded-lg border border-line/70 bg-elevated/30 p-3 md:grid-cols-[150px_minmax(0,1fr)]">
      <div
        className="relative mx-auto aspect-[9/16] w-[150px] overflow-hidden rounded-lg bg-gradient-to-b from-slate-700 via-slate-800 to-slate-900"
        aria-hidden
      >
        {/* Условный силуэт говорящего, чтобы было видно, что субтитры его не закрывают. */}
        <div className="absolute left-1/2 top-[22%] h-[22%] w-[38%] -translate-x-1/2 rounded-full bg-slate-500/50" />
        <div className="absolute left-1/2 top-[42%] h-[40%] w-[70%] -translate-x-1/2 rounded-t-[40%] bg-slate-500/35" />
        {look.callouts && (
          <div
            className="absolute left-1/2 flex -translate-x-1/2 -translate-y-1/2 items-center gap-1 rounded-xl border px-2 py-1"
            style={{
              top: `${(look.position === "top" ? 0.5 : 0.12) * 100}%`,
              borderColor: accent,
              background: "rgba(10,11,15,0.8)",
            }}
          >
            <span className="text-sm">📈</span>
            <span className="text-sm font-black" style={{ color: accent }}>
              x3
            </span>
          </div>
        )}
        <div
          className="absolute inset-x-2 flex -translate-y-1/2 flex-wrap justify-center gap-x-1 text-center leading-tight"
          style={{
            top: `${sampleY * 100}%`,
            fontFamily: font.family,
            fontWeight: font.weight,
            fontSize: size,
          }}
        >
          {words.map((word, index) => {
            const active = index === 1;
            const boxed = active && highlight === "box";
            return (
              <span
                key={word}
                className="rounded px-0.5"
                style={{
                  background: boxed ? accent : "transparent",
                  color: boxed ? "#0B0C10" : active && highlight === "color" ? accent : text,
                  textShadow: boxed ? "none" : "0 1px 3px rgba(0,0,0,0.9), 0 0 1px #000",
                  textTransform: uppercase ? "uppercase" : "none",
                }}
              >
                {word}
              </span>
            );
          })}
        </div>
        {look.position === "auto" && (
          <span className="absolute bottom-1 left-1 rounded bg-black/50 px-1 text-[9px] text-white/80">
            {t("look.position.auto")}
          </span>
        )}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-[11px] text-muted">
          {t("look.position")}
          <select
            value={look.position}
            onChange={(event) => set("position", event.target.value as CaptionPosition)}
            className={selectClass}
          >
            {POSITIONS.map((value) => (
              <option key={value} value={value}>
                {t(`look.position.${value}`)}
              </option>
            ))}
          </select>
        </label>

        <label className="text-[11px] text-muted">
          {t("look.animation")}
          <select
            value={look.style ?? ""}
            onChange={(event) => set("style", (event.target.value || null) as CaptionAnimation | null)}
            className={selectClass}
          >
            <option value="">{t("look.fromStyle")}</option>
            {ANIMATIONS.map((value) => (
              <option key={value} value={value}>
                {t(`look.animation.${value}`)}
              </option>
            ))}
          </select>
        </label>

        <label className="text-[11px] text-muted">
          {t("look.highlight")}
          <select
            value={look.highlight ?? ""}
            onChange={(event) => set("highlight", (event.target.value || null) as CaptionHighlight | null)}
            className={selectClass}
          >
            <option value="">{t("look.fromStyle")}</option>
            {HIGHLIGHTS.map((value) => (
              <option key={value} value={value}>
                {t(`look.highlight.${value}`)}
              </option>
            ))}
          </select>
        </label>

        <label className="text-[11px] text-muted">
          {t("look.font")}
          <select
            value={look.font ?? ""}
            onChange={(event) => set("font", (event.target.value || null) as CaptionFont | null)}
            className={selectClass}
          >
            <option value="">{t("look.fromStyle")}</option>
            {FONTS.map((value) => (
              <option key={value} value={value} style={{ fontFamily: FONT_CSS[value].family }}>
                {t(`look.font.${value}`)}
              </option>
            ))}
          </select>
        </label>

        <ColorField
          label={t("look.textColor")}
          value={look.text_color}
          fallback={base.text}
          onChange={(value) => set("text_color", value)}
        />
        <ColorField
          label={t("look.accentColor")}
          value={look.accent_color}
          fallback={base.accent}
          onChange={(value) => set("accent_color", value)}
        />

        <div className="text-[11px] text-muted">
          {t("look.size")}
          <div className="mt-1 flex gap-1">
            {SIZES.map((value) => (
              <button
                key={value}
                type="button"
                onClick={() => set("size", value)}
                className={cn(
                  "h-8 flex-1 rounded-lg border text-xs uppercase",
                  look.size === value ? "border-accent bg-accent/15 text-ink" : "border-line text-muted hover:text-ink",
                )}
              >
                {value}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-col gap-1.5 text-[11px] text-muted">
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={uppercase}
              onChange={(event) => set("uppercase", event.target.checked)}
              className="accent-[#F97316]"
            />
            {t("look.uppercase")}
          </label>
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={look.callouts}
              onChange={(event) => set("callouts", event.target.checked)}
              className="accent-[#F97316]"
            />
            {t("look.callouts")}
          </label>
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={look.hook}
              onChange={(event) => set("hook", event.target.checked)}
              className="accent-[#F97316]"
            />
            {t("look.hook")}
          </label>
        </div>
      </div>
    </div>
  );
}

/** Вид для запроса: null превращается в пустую строку, чтобы сбросить поле к стилю. */
export function lookPayload(look: CaptionLook): Record<keyof CaptionLook, string | boolean> {
  const entries = Object.entries(look).map(([key, value]) => [key, value === null ? "" : value]);
  return Object.fromEntries(entries) as Record<keyof CaptionLook, string | boolean>;
}

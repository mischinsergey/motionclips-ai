"use client";

import {
  ArrowRight,
  AudioLines,
  Check,
  ChevronDown,
  Clock,
  EyeOff,
  Flame,
  Frown,
  Mic,
  MousePointerClick,
  ScanFace,
  Scissors,
  Smile,
  Sparkles,
  Target,
  TrendingDown,
  Wallet,
  Wand2,
  ZoomIn,
} from "lucide-react";
import Link from "next/link";

import { SiteFooter, SiteHeader } from "@/components/site-header";
import { useI18n } from "@/lib/i18n";
import { PLANS, formatRub } from "@/lib/site";

const PAINS = [
  { icon: Mic, key: "pain1" },
  { icon: Clock, key: "pain2" },
  { icon: TrendingDown, key: "pain3" },
  { icon: EyeOff, key: "pain4" },
  { icon: Wallet, key: "pain5" },
  { icon: Target, key: "pain6" },
];

const FEATURES = [
  { icon: Sparkles, key: "picks" },
  { icon: Scissors, key: "cuts" },
  { icon: ZoomIn, key: "zooms" },
  { icon: AudioLines, key: "captions" },
  { icon: Smile, key: "callouts" },
  { icon: ScanFace, key: "faces" },
];

const STEPS = ["land.step1", "land.step2", "land.step3", "land.step4"];
const AUDIENCE = ["aud1", "aud2", "aud3", "aud4", "aud5", "aud6"];
const FAQ = ["q1", "q2", "q3", "q4", "q5", "q6", "q7", "q8", "q9"];

/** Схематичный вертикальный клип: субтитры по словам, плашка-образ, оценка момента. */
function PhoneMock({
  score,
  emoji,
  value,
  words,
  active,
  tone,
  captionTop,
}: {
  score: number;
  emoji: string;
  value?: string;
  words: string[];
  active: number;
  tone?: string;
  captionTop: string;
}) {
  return (
    <div className="relative aspect-[9/16] w-full overflow-hidden rounded-[1.6rem] border border-white/10 bg-gradient-to-b from-slate-700/80 via-slate-800 to-slate-950 shadow-2xl shadow-black/50">
      <div className="absolute left-1/2 top-[24%] h-[20%] w-[36%] -translate-x-1/2 rounded-full bg-slate-400/25" />
      <div className="absolute left-1/2 top-[42%] h-[42%] w-[72%] -translate-x-1/2 rounded-t-[45%] bg-slate-400/15" />
      <div className="absolute left-0 top-0 h-1 w-2/3 bg-gradient-to-r from-violet-400 to-cyan-300" />
      <span className="absolute right-2 top-3 rounded-full bg-black/60 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
        {score}/100
      </span>
      <div className="absolute left-1/2 top-[10%] flex -translate-x-1/2 items-center gap-1.5 rounded-xl border border-white/15 bg-black/70 px-2.5 py-1">
        <span className="text-lg">{emoji}</span>
        {value && <span className={`whitespace-nowrap text-base font-black ${tone ?? ""}`}>{value}</span>}
      </div>
      <div
        className="absolute inset-x-2 flex flex-wrap justify-center gap-1 text-center text-[13px] font-black uppercase leading-tight"
        style={{ top: captionTop }}
      >
        {words.map((word, index) => (
          <span
            key={word}
            className={
              index === active
                ? "rounded bg-orange-500 px-1 text-black"
                : "px-0.5 text-white [text-shadow:0_1px_3px_#000]"
            }
          >
            {word}
          </span>
        ))}
      </div>
    </div>
  );
}

export default function LandingPage() {
  const { t } = useI18n();

  return (
    <div className="relative overflow-hidden">
      <div className="pointer-events-none absolute inset-x-0 top-[-18rem] mx-auto h-[36rem] w-[64rem] rounded-full bg-violet-600/25 blur-[140px]" />
      <div className="pointer-events-none absolute left-1/2 top-[6rem] h-[22rem] w-[40rem] -translate-x-1/2 rounded-full bg-cyan-500/15 blur-[120px]" />

      <SiteHeader />

      {/* Хук: результат, который хочется получить, и снятие страха «дорого/сложно». */}
      <section className="relative z-10 mx-auto grid max-w-6xl items-center gap-12 px-6 pb-16 pt-14 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:pt-20">
        <div>
          <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs text-muted">
            <Wand2 size={12} className="text-violet-300" />
            {t("land.badge")}
          </span>
          <h1 className="mt-6 text-balance text-4xl font-medium leading-[1.06] tracking-tight sm:text-5xl lg:text-6xl">
            {t("land.title1")}
            <span className="block bg-gradient-to-r from-violet-300 via-white to-cyan-200 bg-clip-text text-transparent">
              {t("land.title2")}
            </span>
          </h1>
          <p className="mt-6 max-w-xl text-pretty text-base leading-relaxed text-muted sm:text-lg">
            {t("land.subtitle")}
          </p>

          <div className="mt-8 flex flex-wrap items-center gap-3">
            <Link
              href="/register"
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-violet-500 to-cyan-400 px-6 py-3 text-sm font-semibold text-canvas transition-transform hover:scale-[1.02]"
            >
              {t("land.cta")}
              <ArrowRight size={16} />
            </Link>
            <a
              href="#how"
              className="inline-flex items-center gap-2 rounded-xl border border-white/12 px-6 py-3 text-sm text-ink transition-colors hover:bg-white/5"
            >
              {t("land.ctaHow")}
            </a>
          </div>

          <ul className="mt-6 flex flex-wrap gap-x-5 gap-y-2 text-xs text-muted">
            {["land.trust1", "land.trust2", "land.trust3"].map((key) => (
              <li key={key} className="flex items-center gap-1.5">
                <Check size={13} className="text-emerald-400" />
                {t(key)}
              </li>
            ))}
          </ul>
        </div>

        <div className="relative mx-auto grid w-full max-w-md grid-cols-3 items-end gap-3">
          <div className="translate-y-6">
            <PhoneMock score={87} emoji="💰" value="8K $" tone="text-orange-400" words={["ВЛОЖИЛИ", "ВСЁ", "В", "РЕКЛАМУ"]} active={1} captionTop="70%" />
          </div>
          <div className="scale-110">
            <PhoneMock score={95} emoji="🚀" value="x3" tone="text-emerald-400" words={["ПРОДАЖИ", "ВЫРОСЛИ", "ВТРОЕ"]} active={1} captionTop="68%" />
          </div>
          <div className="translate-y-6">
            <PhoneMock score={78} emoji="🤯" words={["Я", "БЫЛ", "В", "ШОКЕ"]} active={3} captionTop="72%" />
          </div>
          <p className="col-span-3 mt-10 text-center text-xs text-muted">{t("land.mockCaption")}</p>
        </div>
      </section>

      {/* Боли: человек узнаёт себя. */}
      <section className="relative z-10 mx-auto max-w-6xl px-6 py-16">
        <p className="text-xs uppercase tracking-[0.2em] text-violet-300">{t("land.painsTag")}</p>
        <h2 className="mt-3 max-w-2xl text-3xl font-medium tracking-tight">{t("land.painsTitle")}</h2>
        <div className="mt-10 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {PAINS.map((pain) => (
            <div key={pain.key} className="rounded-xl border border-white/8 bg-surface/40 p-5">
              <pain.icon size={18} className="text-rose-300" />
              <p className="mt-4 text-sm font-medium">{t(`land.${pain.key}.title`)}</p>
              <p className="mt-1.5 text-xs leading-relaxed text-muted">{t(`land.${pain.key}.body`)}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Было / стало. */}
      <section className="relative z-10 mx-auto max-w-6xl px-6 py-10">
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl border border-white/8 bg-surface/40 p-7">
            <div className="flex items-center gap-2 text-sm text-muted">
              <Frown size={16} className="text-rose-300" />
              {t("land.beforeTitle")}
            </div>
            <ul className="mt-5 space-y-3 text-sm text-ink/80">
              {["land.before1", "land.before2", "land.before3", "land.before4"].map((key) => (
                <li key={key} className="flex gap-2">
                  <span className="text-rose-300">✕</span>
                  {t(key)}
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-2xl border border-violet-400/30 bg-gradient-to-br from-violet-600/20 via-surface/60 to-cyan-500/10 p-7">
            <div className="flex items-center gap-2 text-sm text-ink">
              <Flame size={16} className="text-orange-300" />
              {t("land.afterTitle")}
            </div>
            <ul className="mt-5 space-y-3 text-sm text-ink">
              {["land.after1", "land.after2", "land.after3", "land.after4"].map((key) => (
                <li key={key} className="flex gap-2">
                  <Check size={16} className="mt-0.5 shrink-0 text-emerald-400" />
                  {t(key)}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      <section id="features" className="relative z-10 mx-auto max-w-6xl scroll-mt-20 px-6 py-16">
        <h2 className="max-w-2xl text-3xl font-medium tracking-tight">{t("land.featuresTitle")}</h2>
        <p className="mt-3 max-w-2xl text-sm text-muted">{t("land.featuresSubtitle")}</p>
        <div className="mt-10 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((feature) => (
            <div
              key={feature.key}
              className="rounded-xl border border-white/8 bg-surface/40 p-5 transition-colors hover:border-white/15"
            >
              <feature.icon size={18} className="text-violet-300" />
              <p className="mt-4 text-sm font-medium">{t(`land.feature.${feature.key}`)}</p>
              <p className="mt-1.5 text-xs leading-relaxed text-muted">{t(`land.featureDesc.${feature.key}`)}</p>
            </div>
          ))}
        </div>
      </section>

      <section id="how" className="relative z-10 mx-auto max-w-6xl scroll-mt-20 px-6 py-16">
        <h2 className="text-3xl font-medium tracking-tight">{t("land.howTitle")}</h2>
        <ol className="mt-10 grid gap-3 md:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((step, index) => (
            <li key={step} className="rounded-xl border border-white/8 bg-surface/40 p-5">
              <span className="text-xs text-violet-300">0{index + 1}</span>
              <p className="mt-3 text-sm leading-relaxed text-ink/90">{t(step)}</p>
            </li>
          ))}
        </ol>
        <div className="mt-8 flex justify-center">
          <Link
            href="/register"
            className="inline-flex items-center gap-2 rounded-xl bg-white px-6 py-3 text-sm font-semibold text-canvas transition-opacity hover:opacity-90"
          >
            <MousePointerClick size={16} />
            {t("land.ctaTry")}
          </Link>
        </div>
      </section>

      <section className="relative z-10 mx-auto max-w-6xl px-6 py-16">
        <h2 className="text-3xl font-medium tracking-tight">{t("land.audienceTitle")}</h2>
        <div className="mt-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {AUDIENCE.map((key) => (
            <div key={key} className="rounded-xl border border-white/8 bg-surface/40 p-5">
              <p className="text-sm font-medium">{t(`land.${key}.title`)}</p>
              <p className="mt-1.5 text-xs leading-relaxed text-muted">{t(`land.${key}.body`)}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="relative z-10 mx-auto max-w-6xl px-6 py-16">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <h2 className="text-3xl font-medium tracking-tight">{t("land.pricingTitle")}</h2>
          <Link href="/pricing" className="inline-flex items-center gap-1.5 text-sm text-violet-300 hover:text-violet-200">
            {t("land.pricingAll")}
            <ArrowRight size={14} />
          </Link>
        </div>
        <div className="mt-8 grid gap-3 md:grid-cols-3">
          {PLANS.slice(0, 3).map((plan) => (
            <Link
              key={plan.id}
              href={plan.priceMonthly === 0 ? "/register" : "/pricing"}
              className={`rounded-xl border p-5 transition-colors hover:border-white/25 ${
                plan.popular ? "border-violet-400/40 bg-violet-600/10" : "border-white/8 bg-surface/40"
              }`}
            >
              <p className="text-sm text-muted">{t(`plan.${plan.id}`)}</p>
              <p className="mt-2 text-2xl font-semibold">
                {plan.priceMonthly === 0 ? t("plan.freePrice") : formatRub(plan.priceMonthly)}
                {plan.priceMonthly > 0 && <span className="text-sm font-normal text-muted"> / {t("plan.month")}</span>}
              </p>
              <p className="mt-1 text-xs text-muted">
                {t(plan.priceMonthly === 0 ? "plan.minutesOnce" : "plan.minutesMonth").replace("{n}", String(plan.minutes))}
              </p>
            </Link>
          ))}
        </div>
      </section>

      <section id="faq" className="relative z-10 mx-auto max-w-3xl scroll-mt-20 px-6 py-16">
        <h2 className="text-center text-3xl font-medium tracking-tight">{t("land.faqTitle")}</h2>
        <div className="mt-10 space-y-2">
          {FAQ.map((key) => (
            <details key={key} className="group rounded-xl border border-white/8 bg-surface/40 px-5 py-4 open:border-white/15">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 text-sm font-medium">
                {t(`faq.${key}`)}
                <ChevronDown size={16} className="shrink-0 text-muted transition-transform group-open:rotate-180" />
              </summary>
              <p className="mt-3 text-sm leading-relaxed text-muted">{t(`faq.${key}.a`)}</p>
            </details>
          ))}
        </div>
      </section>

      <section className="relative z-10 mx-auto max-w-6xl px-6 pb-8 pt-8">
        <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-gradient-to-br from-violet-600/25 via-surface to-cyan-500/15 p-10 text-center">
          <h2 className="text-2xl font-medium tracking-tight sm:text-3xl">{t("land.finalTitle")}</h2>
          <p className="mx-auto mt-3 max-w-lg text-sm text-muted">{t("land.finalBody")}</p>
          <Link
            href="/register"
            className="mt-7 inline-flex items-center gap-2 rounded-xl bg-white px-6 py-3 text-sm font-semibold text-canvas transition-opacity hover:opacity-90"
          >
            {t("land.cta")}
            <ArrowRight size={16} />
          </Link>
        </div>
      </section>

      <SiteFooter />
    </div>
  );
}

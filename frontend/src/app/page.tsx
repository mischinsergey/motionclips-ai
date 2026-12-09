"use client";

import {
  ArrowRight,
  AudioLines,
  Clapperboard,
  Gauge,
  Layers,
  ScanFace,
  ShieldCheck,
  Sparkles,
  Wand2,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { readTokens } from "@/lib/storage";

const FEATURES = [
  { icon: ScanFace, title: "reframe", body: "hero.feature.reframe" },
  { icon: AudioLines, title: "captions", body: "hero.feature.captions" },
  { icon: Sparkles, title: "picks", body: "hero.feature.picks" },
  { icon: ShieldCheck, title: "claims", body: "hero.feature.claims" },
  { icon: Layers, title: "styles", body: "hero.feature.styles" },
  { icon: Gauge, title: "fast", body: "hero.feature.fast" },
];

const STEPS = ["hero.step1", "hero.step2", "hero.step3"];

export default function LandingPage() {
  const { t, locale, setLocale } = useI18n();
  const [signedIn, setSignedIn] = useState(false);

  useEffect(() => {
    setSignedIn(Boolean(readTokens()));
  }, []);

  return (
    <div className="relative overflow-hidden">
      <div className="pointer-events-none absolute inset-x-0 top-[-18rem] mx-auto h-[36rem] w-[64rem] rounded-full bg-violet-600/25 blur-[140px]" />
      <div className="pointer-events-none absolute left-1/2 top-[6rem] h-[22rem] w-[40rem] -translate-x-1/2 rounded-full bg-cyan-500/15 blur-[120px]" />

      <header className="relative z-10 mx-auto flex h-20 max-w-6xl items-center justify-between px-6">
        <Link href="/" className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-violet-500 to-cyan-400 text-canvas">
            <Clapperboard size={17} />
          </span>
          <span className="text-sm font-semibold tracking-tight">MotionClips AI</span>
        </Link>

        <nav className="hidden items-center gap-7 text-sm text-muted md:flex">
          <a href="#features" className="transition-colors hover:text-ink">
            {t("land.features")}
          </a>
          <a href="#how" className="transition-colors hover:text-ink">
            {t("land.how")}
          </a>
          <a href="#modes" className="transition-colors hover:text-ink">
            {t("land.modes")}
          </a>
        </nav>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setLocale(locale === "ru" ? "en" : "ru")}
            className="rounded-lg px-2.5 py-1.5 text-xs text-muted transition-colors hover:bg-elevated hover:text-ink"
          >
            {locale === "ru" ? "EN" : "RU"}
          </button>
          {signedIn ? (
            <Link
              href="/dashboard"
              className="rounded-lg bg-white px-4 py-2 text-sm font-medium text-canvas transition-opacity hover:opacity-90"
            >
              {t("land.open")}
            </Link>
          ) : (
            <>
              <Link
                href="/login"
                className="rounded-lg px-3 py-2 text-sm text-muted transition-colors hover:text-ink"
              >
                {t("land.login")}
              </Link>
              <Link
                href="/register"
                className="rounded-lg bg-white px-4 py-2 text-sm font-medium text-canvas transition-opacity hover:opacity-90"
              >
                {t("land.start")}
              </Link>
            </>
          )}
        </div>
      </header>

      <section className="relative z-10 mx-auto max-w-4xl px-6 pb-10 pt-16 text-center sm:pt-24">
        <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs text-muted">
          <Wand2 size={12} className="text-violet-300" />
          {t("land.badge")}
        </span>

        <h1 className="mt-7 text-balance text-5xl font-medium leading-[1.05] tracking-tight sm:text-6xl">
          {t("land.title1")}
          <span className="block bg-gradient-to-r from-violet-300 via-white to-cyan-200 bg-clip-text text-transparent">
            {t("land.title2")}
          </span>
        </h1>

        <p className="mx-auto mt-6 max-w-2xl text-pretty text-base leading-relaxed text-muted sm:text-lg">
          {t("land.subtitle")}
        </p>

        <div className="mt-9 flex flex-wrap items-center justify-center gap-3">
          <Link
            href="/register"
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-violet-500 to-cyan-400 px-6 py-3 text-sm font-semibold text-canvas transition-transform hover:scale-[1.02]"
          >
            {t("land.cta")}
            <ArrowRight size={16} />
          </Link>
          <Link
            href="/login"
            className="inline-flex items-center gap-2 rounded-xl border border-white/12 px-6 py-3 text-sm text-ink transition-colors hover:bg-white/5"
          >
            {t("land.demo")}
          </Link>
        </div>

        <dl className="mx-auto mt-14 grid max-w-2xl grid-cols-3 gap-6 text-center">
          {[
            { value: "1080×1920", label: t("land.stat1") },
            { value: "RU / EN", label: t("land.stat2") },
            { value: "0", label: t("land.stat3") },
          ].map((item) => (
            <div key={item.label}>
              <dt className="text-xl font-medium tracking-tight sm:text-2xl">{item.value}</dt>
              <dd className="mt-1 text-xs text-muted">{item.label}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section id="modes" className="relative z-10 mx-auto max-w-6xl px-6 py-16">
        <div className="grid gap-4 md:grid-cols-2">
          {[
            {
              title: "Repurpose Studio",
              body: t("land.repurpose"),
              href: "/register",
              gradient: "from-violet-600/30 via-violet-900/10 to-transparent",
              tag: t("land.mode1tag"),
            },
            {
              title: "Product Ads",
              body: t("land.ads"),
              href: "/register",
              gradient: "from-cyan-500/25 via-cyan-900/10 to-transparent",
              tag: t("land.mode2tag"),
            },
          ].map((card) => (
            <Link
              key={card.title}
              href={card.href}
              className="group relative overflow-hidden rounded-2xl border border-white/10 bg-surface/60 p-7 transition-colors hover:border-white/20"
            >
              <div
                className={`pointer-events-none absolute inset-0 bg-gradient-to-br ${card.gradient} opacity-70`}
              />
              <div className="relative">
                <span className="text-[11px] uppercase tracking-widest text-muted">
                  {card.tag}
                </span>
                <h3 className="mt-3 text-2xl font-medium tracking-tight">{card.title}</h3>
                <p className="mt-2 max-w-md text-sm leading-relaxed text-muted">{card.body}</p>
                <span className="mt-6 inline-flex items-center gap-1.5 text-sm text-ink">
                  {t("land.try")}
                  <ArrowRight
                    size={14}
                    className="transition-transform group-hover:translate-x-0.5"
                  />
                </span>
              </div>
            </Link>
          ))}
        </div>
      </section>

      <section id="features" className="relative z-10 mx-auto max-w-6xl px-6 py-16">
        <h2 className="max-w-xl text-3xl font-medium tracking-tight">{t("land.featuresTitle")}</h2>
        <div className="mt-10 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((feature) => (
            <div
              key={feature.title}
              className="rounded-xl border border-white/8 bg-surface/40 p-5 transition-colors hover:border-white/15"
            >
              <feature.icon size={18} className="text-violet-300" />
              <p className="mt-4 text-sm font-medium">{t(`land.feature.${feature.title}`)}</p>
              <p className="mt-1.5 text-xs leading-relaxed text-muted">{t(feature.body)}</p>
            </div>
          ))}
        </div>
      </section>

      <section id="how" className="relative z-10 mx-auto max-w-6xl px-6 py-16">
        <h2 className="text-3xl font-medium tracking-tight">{t("land.howTitle")}</h2>
        <ol className="mt-10 grid gap-3 md:grid-cols-3">
          {STEPS.map((step, index) => (
            <li key={step} className="rounded-xl border border-white/8 bg-surface/40 p-5">
              <span className="text-xs text-violet-300">0{index + 1}</span>
              <p className="mt-3 text-sm leading-relaxed text-ink/90">{t(step)}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="relative z-10 mx-auto max-w-6xl px-6 pb-24 pt-8">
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

        <footer className="mt-14 flex flex-wrap items-center justify-between gap-4 border-t border-white/8 pt-6 text-xs text-muted">
          <span>© {new Date().getFullYear()} MotionClips AI</span>
          <div className="flex gap-5">
            <a href="#features" className="hover:text-ink">
              {t("land.features")}
            </a>
            <a href="#how" className="hover:text-ink">
              {t("land.how")}
            </a>
            <Link href="/login" className="hover:text-ink">
              {t("land.login")}
            </Link>
          </div>
        </footer>
      </section>
    </div>
  );
}

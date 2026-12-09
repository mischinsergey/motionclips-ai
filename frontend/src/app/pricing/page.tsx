"use client";

import { Check, ChevronDown, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { SiteFooter, SiteHeader } from "@/components/site-header";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import { PLANS, YEARLY_DISCOUNT } from "@/lib/site";

const FAQ = ["p1", "p2", "p3", "p4"];

export default function PricingPage() {
  const { t, locale } = useI18n();

  // Цены хранятся в рублях; в английской локали показываем доллары.
  const USD_RATE = 100;
  const formatPrice = (rub: number) =>
    locale === "en" ? `$${Math.round(rub / USD_RATE)}` : `${new Intl.NumberFormat("ru-RU").format(Math.round(rub))} ₽`;
  const [yearly, setYearly] = useState(false);

  return (
    <div className="relative overflow-hidden">
      <div className="pointer-events-none absolute inset-x-0 top-[-18rem] mx-auto h-[30rem] w-[56rem] rounded-full bg-violet-600/20 blur-[140px]" />
      <SiteHeader />

      <section className="relative z-10 mx-auto max-w-6xl px-6 pb-10 pt-14 text-center">
        <h1 className="text-4xl font-medium tracking-tight sm:text-5xl">{t("pricing.title")}</h1>
        <p className="mx-auto mt-4 max-w-2xl text-sm text-muted sm:text-base">{t("pricing.subtitle")}</p>

        <div className="mt-8 inline-flex rounded-xl border border-white/10 bg-surface/60 p-1 text-sm">
          {[false, true].map((value) => (
            <button
              key={String(value)}
              type="button"
              onClick={() => setYearly(value)}
              className={cn(
                "rounded-lg px-4 py-1.5 transition-colors",
                yearly === value ? "bg-white text-canvas" : "text-muted hover:text-ink",
              )}
            >
              {value ? t("pricing.yearly") : t("pricing.monthly")}
              {value && (
                <span className="ml-1.5 rounded bg-emerald-500/20 px-1.5 text-[11px] text-emerald-300">
                  −{Math.round(YEARLY_DISCOUNT * 100)}%
                </span>
              )}
            </button>
          ))}
        </div>
      </section>

      <section className="relative z-10 mx-auto grid max-w-6xl gap-4 px-6 md:grid-cols-2 lg:grid-cols-4">
        {PLANS.map((plan) => {
          const price = yearly ? plan.priceMonthly * (1 - YEARLY_DISCOUNT) : plan.priceMonthly;
          const free = plan.priceMonthly === 0;
          return (
            <div
              key={plan.id}
              className={cn(
                "relative flex flex-col rounded-2xl border p-6",
                plan.popular
                  ? "border-violet-400/50 bg-gradient-to-b from-violet-600/20 to-surface/60"
                  : "border-white/10 bg-surface/50",
              )}
            >
              {plan.popular && (
                <span className="absolute -top-3 left-6 rounded-full bg-gradient-to-r from-violet-500 to-cyan-400 px-3 py-0.5 text-[11px] font-semibold text-canvas">
                  {t("pricing.popular")}
                </span>
              )}
              <p className="text-sm font-medium">{t(`plan.${plan.id}`)}</p>
              <p className="mt-1 text-xs text-muted">{t(`plan.${plan.id}.for`)}</p>
              <p className="mt-5 text-3xl font-semibold tabular-nums">
                {free ? t("plan.freePrice") : formatPrice(plan.priceMonthly)}
                {!free && <span className="text-sm font-normal text-muted"> / {t("plan.month")}</span>}
              </p>
              {!free && yearly && (
                <p className="mt-1 text-xs text-muted">
                  {t("pricing.billedYearly").replace("{sum}", formatPrice(plan.priceMonthly * 12))}
                </p>
              )}
              <p className="mt-3 text-sm text-ink">
                {t(free ? "plan.minutesOnce" : "plan.minutesMonth").replace("{n}", String(plan.minutes))}
              </p>
              <ul className="mt-5 flex-1 space-y-2 text-xs text-muted">
                {plan.features.map((feature) => (
                  <li key={feature} className="flex gap-2">
                    <Check size={14} className="shrink-0 text-emerald-400" />
                    {t(feature)}
                  </li>
                ))}
              </ul>
              <Link
                href={free ? "/register" : `/contacts?plan=${plan.id}`}
                className={cn(
                  "mt-6 inline-flex h-10 items-center justify-center rounded-xl text-sm font-medium transition-opacity hover:opacity-90",
                  plan.popular || free ? "bg-white text-canvas" : "border border-white/15 text-ink",
                )}
              >
                {free ? t("land.cta") : t("pricing.choose")}
              </Link>
            </div>
          );
        })}
      </section>

      <section className="relative z-10 mx-auto mt-8 flex max-w-6xl flex-wrap items-center justify-center gap-x-6 gap-y-2 px-6 text-xs text-muted">
        <span className="flex items-center gap-1.5">
          <ShieldCheck size={14} className="text-emerald-400" />
          {t("pricing.noAutoCharge")}
        </span>
        <span>{t("pricing.unusedNote")}</span>
        <span>{t("pricing.refundNote")}</span>
      </section>

      <section className="relative z-10 mx-auto max-w-3xl px-6 py-16">
        <h2 className="text-center text-2xl font-medium tracking-tight">{t("land.faqTitle")}</h2>
        <div className="mt-8 space-y-2">
          {FAQ.map((key) => (
            <details key={key} className="group rounded-xl border border-white/8 bg-surface/40 px-5 py-4">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 text-sm font-medium">
                {t(`pricing.faq.${key}`)}
                <ChevronDown size={16} className="shrink-0 text-muted transition-transform group-open:rotate-180" />
              </summary>
              <p className="mt-3 text-sm leading-relaxed text-muted">{t(`pricing.faq.${key}.a`)}</p>
            </details>
          ))}
        </div>
      </section>

      <SiteFooter />
    </div>
  );
}

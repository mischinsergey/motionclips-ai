"use client";

import { Check, Copy, Gift, Link2, UserPlus, Users } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { AppShell } from "@/components/app-shell";
import { SiteFooter, SiteHeader } from "@/components/site-header";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/client";
import { useI18n } from "@/lib/i18n";
import { SITE } from "@/lib/site";
import { readTokens } from "@/lib/storage";

type Summary = { code: string; invited: number; credits_earned: number; bonus: number };

const STEPS = [
  { icon: Link2, key: "ref.step1" },
  { icon: UserPlus, key: "ref.step2" },
  { icon: Gift, key: "ref.step3" },
];

function HowItWorks({ bonus }: { bonus: number }) {
  const { t } = useI18n();
  return (
    <div className="grid gap-3 md:grid-cols-3">
      {STEPS.map((step, index) => (
        <div key={step.key} className="rounded-xl border border-white/8 bg-surface/40 p-5">
          <step.icon size={18} className="text-violet-300" />
          <p className="mt-3 text-xs text-violet-300">0{index + 1}</p>
          <p className="mt-1 text-sm leading-relaxed">{t(step.key).replace("{bonus}", String(bonus))}</p>
        </div>
      ))}
    </div>
  );
}

function Dashboard() {
  const { t } = useI18n();
  const [summary, setSummary] = useState<Summary | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.auth
      .referral()
      .then(setSummary)
      .catch((caught) => setError(caught instanceof Error ? caught.message : t("error.generic")));
  }, [t]);

  const link = summary ? `${window.location.origin}/register?ref=${summary.code}` : "";
  const text = encodeURIComponent(t("ref.shareText"));
  const shares = [
    { name: "Telegram", href: `https://t.me/share/url?url=${encodeURIComponent(link)}&text=${text}` },
    { name: "WhatsApp", href: `https://wa.me/?text=${text}%20${encodeURIComponent(link)}` },
    { name: "VK", href: `https://vk.com/share.php?url=${encodeURIComponent(link)}` },
  ];

  async function copy() {
    await navigator.clipboard.writeText(link);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <AppShell>
      <div className="mb-8">
        <h1 className="text-2xl font-semibold tracking-tight">{t("ref.title")}</h1>
        <p className="mt-1 text-sm text-muted">
          {t("ref.subtitle").replace("{bonus}", String(summary?.bonus ?? SITE.referralBonusCredits))}
        </p>
      </div>

      {error && (
        <div className="mb-6 rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
          {error}
        </div>
      )}

      {!summary ? (
        <div className="skeleton h-40 rounded-xl" />
      ) : (
        <div className="space-y-6">
          <Card>
            <p className="text-xs text-muted">{t("ref.yourLink")}</p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <code className="flex-1 truncate rounded-lg border border-line bg-canvas/60 px-3 py-2 text-sm">
                {link}
              </code>
              <Button onClick={() => void copy()}>
                {copied ? <Check size={15} /> : <Copy size={15} />}
                {copied ? t("ref.copied") : t("ref.copy")}
              </Button>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              {shares.map((share) => (
                <a
                  key={share.name}
                  href={share.href}
                  target="_blank"
                  rel="noreferrer"
                  className="rounded-lg border border-white/10 px-3 py-1.5 text-xs text-muted transition-colors hover:bg-white/5 hover:text-ink"
                >
                  {share.name}
                </a>
              ))}
            </div>
          </Card>

          <div className="grid gap-4 sm:grid-cols-2">
            <Card className="flex items-center gap-3">
              <Users size={18} className="text-violet-300" />
              <div>
                <p className="text-xs text-muted">{t("ref.invited")}</p>
                <p className="text-xl font-semibold tabular-nums">{summary.invited}</p>
              </div>
            </Card>
            <Card className="flex items-center gap-3">
              <Gift size={18} className="text-emerald-300" />
              <div>
                <p className="text-xs text-muted">{t("ref.earned")}</p>
                <p className="text-xl font-semibold tabular-nums">{summary.credits_earned}</p>
              </div>
            </Card>
          </div>

          <HowItWorks bonus={summary.bonus} />
        </div>
      )}
    </AppShell>
  );
}

function Public() {
  const { t } = useI18n();
  return (
    <div className="relative overflow-hidden">
      <div className="pointer-events-none absolute inset-x-0 top-[-18rem] mx-auto h-[30rem] w-[56rem] rounded-full bg-violet-600/20 blur-[140px]" />
      <SiteHeader />
      <section className="relative z-10 mx-auto max-w-4xl px-6 pb-10 pt-14 text-center">
        <Gift size={28} className="mx-auto text-violet-300" />
        <h1 className="mt-4 text-4xl font-medium tracking-tight">{t("ref.title")}</h1>
        <p className="mx-auto mt-3 max-w-xl text-sm text-muted">
          {t("ref.subtitle").replace("{bonus}", String(SITE.referralBonusCredits))}
        </p>
        <Link
          href="/register"
          className="mt-7 inline-flex items-center gap-2 rounded-xl bg-white px-6 py-3 text-sm font-semibold text-canvas hover:opacity-90"
        >
          {t("ref.getLink")}
        </Link>
      </section>
      <section className="relative z-10 mx-auto max-w-6xl px-6">
        <HowItWorks bonus={SITE.referralBonusCredits} />
      </section>
      <SiteFooter />
    </div>
  );
}

export default function ReferralPage() {
  const [signedIn, setSignedIn] = useState<boolean | null>(null);
  useEffect(() => setSignedIn(Boolean(readTokens())), []);
  if (signedIn === null) return null;
  return signedIn ? <Dashboard /> : <Public />;
}

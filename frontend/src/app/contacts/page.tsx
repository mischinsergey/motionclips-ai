"use client";

import { Mail, MessageCircle, Send } from "lucide-react";
import { useEffect, useState } from "react";

import { SiteFooter, SiteHeader } from "@/components/site-header";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useI18n } from "@/lib/i18n";
import { SITE } from "@/lib/site";

const TOPICS = ["question", "plan", "bug", "partner"] as const;

export default function ContactsPage() {
  const { t } = useI18n();
  const [name, setName] = useState("");
  const [contact, setContact] = useState("");
  const [topic, setTopic] = useState<(typeof TOPICS)[number]>("question");
  const [plan, setPlan] = useState<string | null>(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    const requested = new URLSearchParams(window.location.search).get("plan");
    if (requested) {
      setPlan(requested);
      setTopic("plan");
    }
  }, []);

  // Отдельного сервера писем пока нет: форма открывает почтовый клиент с готовым письмом.
  const mailto = () => {
    const subject = `${t(`contacts.topic.${topic}`)}${plan ? `: ${t(`plan.${plan}`)}` : ""}`;
    const body = [message, "", `${t("contacts.name")}: ${name}`, `${t("contacts.contact")}: ${contact}`].join("\n");
    return `mailto:${SITE.supportEmail}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  };

  return (
    <div className="relative overflow-hidden">
      <div className="pointer-events-none absolute inset-x-0 top-[-18rem] mx-auto h-[30rem] w-[56rem] rounded-full bg-violet-600/20 blur-[140px]" />
      <SiteHeader />

      <section className="relative z-10 mx-auto max-w-6xl px-6 pb-6 pt-14">
        <h1 className="text-4xl font-medium tracking-tight">{t("contacts.title")}</h1>
        <p className="mt-3 max-w-2xl text-sm text-muted">{t("contacts.subtitle")}</p>
      </section>

      <section className="relative z-10 mx-auto grid max-w-6xl gap-6 px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <div className="space-y-3">
          <a
            href={`mailto:${SITE.supportEmail}`}
            className="flex items-center gap-4 rounded-xl border border-white/8 bg-surface/40 p-5 transition-colors hover:border-white/20"
          >
            <Mail size={20} className="text-violet-300" />
            <div>
              <p className="text-xs text-muted">{t("contacts.email")}</p>
              <p className="text-sm font-medium">{SITE.supportEmail}</p>
            </div>
          </a>
          <a
            href={`https://t.me/${SITE.telegram}`}
            target="_blank"
            rel="noreferrer"
            className="flex items-center gap-4 rounded-xl border border-white/8 bg-surface/40 p-5 transition-colors hover:border-white/20"
          >
            <MessageCircle size={20} className="text-cyan-300" />
            <div>
              <p className="text-xs text-muted">Telegram</p>
              <p className="text-sm font-medium">@{SITE.telegram}</p>
            </div>
          </a>
          <div className="rounded-xl border border-white/8 bg-surface/40 p-5 text-sm text-muted">
            <p className="font-medium text-ink">{t("contacts.hoursTitle")}</p>
            <p className="mt-1.5 text-xs leading-relaxed">{t("contacts.hours")}</p>
          </div>
          <div className="rounded-xl border border-violet-400/30 bg-violet-600/10 p-5">
            <p className="text-sm font-medium">{t("contacts.feedbackTitle")}</p>
            <p className="mt-1.5 text-xs leading-relaxed text-muted">{t("contacts.feedbackBody")}</p>
          </div>
        </div>

        <form
          className="space-y-4 rounded-2xl border border-white/10 bg-surface/50 p-6"
          onSubmit={(event) => {
            event.preventDefault();
            window.location.href = mailto();
          }}
        >
          <p className="text-sm font-medium">{t("contacts.formTitle")}</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="contact-name">{t("contacts.name")}</Label>
              <Input id="contact-name" value={name} onChange={(event) => setName(event.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="contact-way">{t("contacts.contact")}</Label>
              <Input
                id="contact-way"
                required
                placeholder={t("contacts.contactHint")}
                value={contact}
                onChange={(event) => setContact(event.target.value)}
              />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="contact-topic">{t("contacts.topic")}</Label>
            <select
              id="contact-topic"
              value={topic}
              onChange={(event) => setTopic(event.target.value as (typeof TOPICS)[number])}
              className="h-10 w-full rounded-lg border border-line bg-surface px-3 text-sm text-ink"
            >
              {TOPICS.map((value) => (
                <option key={value} value={value}>
                  {t(`contacts.topic.${value}`)}
                </option>
              ))}
            </select>
            {plan && topic === "plan" && (
              <p className="text-xs text-violet-300">
                {t("contacts.planChosen").replace("{plan}", t(`plan.${plan}`))}
              </p>
            )}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="contact-message">{t("contacts.message")}</Label>
            <Textarea
              id="contact-message"
              rows={5}
              required
              value={message}
              onChange={(event) => setMessage(event.target.value)}
            />
          </div>
          <Button type="submit">
            <Send size={15} />
            {t("contacts.send")}
          </Button>
          <p className="text-[11px] text-muted/70">{t("contacts.sendHint")}</p>
        </form>
      </section>

      <SiteFooter />
    </div>
  );
}

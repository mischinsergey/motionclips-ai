"use client";

import { Clapperboard, Menu, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import { captureReferral, readTokens } from "@/lib/storage";

const LINKS = [
  { href: "/#features", key: "site.nav.features" },
  { href: "/#how", key: "site.nav.how" },
  { href: "/pricing", key: "site.nav.pricing" },
  { href: "/#faq", key: "site.nav.faq" },
  { href: "/contacts", key: "site.nav.contacts" },
  { href: "/referral", key: "site.nav.referral" },
];

/** Шапка публичных страниц: меню по центру, вход и регистрация справа сверху. */
export function SiteHeader() {
  const { t, locale, setLocale } = useI18n();
  const pathname = usePathname();
  const [signedIn, setSignedIn] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    setSignedIn(Boolean(readTokens()));
    captureReferral();
  }, []);

  return (
    <header className="sticky top-0 z-30 border-b border-white/5 bg-canvas/70 backdrop-blur-xl">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-6">
        <Link href="/" className="flex shrink-0 items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-violet-500 to-cyan-400 text-canvas">
            <Clapperboard size={17} />
          </span>
          <span className="text-sm font-semibold tracking-tight">MotionClips AI</span>
        </Link>

        <nav className="hidden items-center gap-5 whitespace-nowrap text-sm text-muted xl:flex">
          {LINKS.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className={cn("transition-colors hover:text-ink", pathname === link.href && "text-ink")}
            >
              {t(link.key)}
            </Link>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setLocale(locale === "ru" ? "en" : "ru")}
            className="rounded-lg px-2.5 py-1.5 text-xs text-muted transition-colors hover:bg-white/5 hover:text-ink"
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
                className="hidden rounded-lg border border-white/12 px-3.5 py-2 text-sm text-ink transition-colors hover:bg-white/5 sm:inline-flex"
              >
                {t("site.login")}
              </Link>
              <Link
                href="/register"
                className="rounded-lg bg-white px-3.5 py-2 text-sm font-medium text-canvas transition-opacity hover:opacity-90"
              >
                {t("site.register")}
              </Link>
            </>
          )}
          <button
            type="button"
            aria-label="menu"
            onClick={() => setOpen((current) => !current)}
            className="rounded-lg p-2 text-muted hover:bg-white/5 hover:text-ink xl:hidden"
          >
            {open ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>
      </div>

      {open && (
        <nav className="border-t border-white/5 px-6 py-3 xl:hidden">
          {LINKS.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              onClick={() => setOpen(false)}
              className="block py-2 text-sm text-muted hover:text-ink"
            >
              {t(link.key)}
            </Link>
          ))}
          {!signedIn && (
            <Link href="/login" className="block py-2 text-sm text-ink">
              {t("site.login")}
            </Link>
          )}
        </nav>
      )}
    </header>
  );
}

export function SiteFooter() {
  const { t } = useI18n();
  return (
    <footer className="relative z-10 mx-auto mt-10 max-w-6xl px-6 pb-10">
      <div className="flex flex-wrap items-center justify-between gap-4 border-t border-white/8 pt-6 text-xs text-muted">
        <span>© {new Date().getFullYear()} MotionClips AI</span>
        <div className="flex flex-wrap gap-5">
          <Link href="/pricing" className="hover:text-ink">
            {t("site.nav.pricing")}
          </Link>
          <Link href="/contacts" className="hover:text-ink">
            {t("site.nav.contacts")}
          </Link>
          <Link href="/referral" className="hover:text-ink">
            {t("site.nav.referral")}
          </Link>
          <Link href="/#faq" className="hover:text-ink">
            {t("site.nav.faq")}
          </Link>
          <Link href="/login" className="hover:text-ink">
            {t("site.login")}
          </Link>
        </div>
      </div>
    </footer>
  );
}

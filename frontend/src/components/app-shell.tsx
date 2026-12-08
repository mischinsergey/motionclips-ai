"use client";

import { Clapperboard, Languages, LogOut, Sparkles } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";

const NAV = [
  { href: "/dashboard", key: "nav.projects", enabled: true },
  { href: "/products", key: "nav.products", enabled: true },
  { href: "/brand-kit", key: "nav.brandKit", enabled: true },
  { href: "/media", key: "nav.media", enabled: true },
  { href: "/billing", key: "nav.billing", enabled: true },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, loading, signOut } = useAuth();
  const { t, locale, setLocale } = useI18n();
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="flex items-center gap-3 text-muted">
          <span className="skeleton h-4 w-4 rounded-full" />
          {t("common.loading")}
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-20 border-b border-line/80 bg-canvas/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-6">
          <Link href="/dashboard" className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent/15 text-accent">
              <Clapperboard size={18} />
            </span>
            <span className="text-sm font-semibold tracking-tight">{t("app.name")}</span>
          </Link>

          <nav className="hidden items-center gap-1 md:flex">
            {NAV.map((item) =>
              item.enabled ? (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "rounded-lg px-3 py-1.5 text-sm transition-colors",
                    pathname.startsWith(item.href)
                      ? "bg-elevated text-ink"
                      : "text-muted hover:text-ink",
                  )}
                >
                  {t(item.key)}
                </Link>
              ) : (
                <span
                  key={item.href}
                  title="Planned for a later stage"
                  className="cursor-not-allowed rounded-lg px-3 py-1.5 text-sm text-muted/40"
                >
                  {t(item.key)}
                </span>
              ),
            )}
          </nav>

          <div className="ml-auto flex items-center gap-2">
            <button
              type="button"
              onClick={() => setLocale(locale === "en" ? "ru" : "en")}
              className="flex h-9 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium text-muted hover:bg-elevated hover:text-ink"
              aria-label={t("common.language")}
            >
              <Languages size={15} />
              {locale.toUpperCase()}
            </button>
            <span className="hidden max-w-[180px] truncate text-xs text-muted sm:block">
              {user.display_name ?? user.email}
            </span>
            <Button variant="ghost" size="icon" onClick={signOut} aria-label={t("common.signOut")}>
              <LogOut size={16} />
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-8">{children}</main>

      <footer className="mx-auto flex max-w-6xl items-center gap-2 px-6 py-8 text-xs text-muted/60">
        <Sparkles size={13} />
        {t("app.tagline")}
      </footer>
    </div>
  );
}

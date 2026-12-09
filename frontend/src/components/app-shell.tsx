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
  { href: "/brand-kit", key: "nav.brandKit", enabled: true },
  { href: "/media", key: "nav.media", enabled: true },
  { href: "/billing", key: "nav.billing", enabled: true },
  { href: "/pricing", key: "nav.pricing", enabled: true },
  { href: "/referral", key: "nav.referral", enabled: true },
  { href: "/contacts", key: "nav.contacts", enabled: true },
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
      <header className="sticky top-0 z-20 border-b border-white/10 bg-canvas/70 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-6">
          <Link href="/dashboard" className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-violet-500 to-cyan-400 text-canvas">
              <Clapperboard size={17} />
            </span>
            <span className="text-sm font-semibold tracking-tight">MotionClips AI</span>
          </Link>

          <nav className="hidden items-center gap-0.5 lg:flex">
            {NAV.filter((item) => item.enabled).map((item) => {
              const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "whitespace-nowrap rounded-lg px-2.5 py-1.5 text-sm transition-colors",
                    active
                      ? "bg-white/10 text-ink"
                      : "text-muted hover:bg-white/5 hover:text-ink",
                  )}
                >
                  {t(item.key)}
                </Link>
              );
            })}
          </nav>

          <div className="ml-auto flex items-center gap-2">
            <button
              type="button"
              onClick={() => setLocale(locale === "ru" ? "en" : "ru")}
              className="rounded-lg px-2.5 py-1.5 text-xs text-muted transition-colors hover:bg-white/5 hover:text-ink"
            >
              {locale === "ru" ? "EN" : "RU"}
            </button>
            <span className="hidden text-xs text-muted xl:inline">{user.email}</span>
            <Button size="sm" variant="secondary" onClick={() => void signOut()}>
              <LogOut size={13} />
              {t("common.signOut")}
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-10">{children}</main>
    </div>
  );
}
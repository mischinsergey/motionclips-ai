"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/lib/auth";
import { ApiError } from "@/lib/client";
import { useI18n } from "@/lib/i18n";
import { captureReferral } from "@/lib/storage";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { t } = useI18n();
  const { signIn, signUp, user, loading } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    captureReferral();
  }, []);

  useEffect(() => {
    if (!loading && user) router.replace("/dashboard");
  }, [loading, user, router]);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") await signIn(email, password);
      else await signUp(email, password, name);
    } catch (caught) {
      if (caught instanceof ApiError) setError(caught.message);
      else setError(t("error.generic"));
    } finally {
      setSubmitting(false);
    }
  }

  const isLogin = mode === "login";

  return (
    <div className="mx-auto flex min-h-screen w-full max-w-md flex-col justify-center px-6">
      <div className="animate-fade-up">
        <p className="mb-2 text-xs font-semibold uppercase tracking-[0.2em] text-accent">
          {t("app.name")}
        </p>
        <h1 className="text-2xl font-semibold tracking-tight">
          {isLogin ? t("auth.loginTitle") : t("auth.registerTitle")}
        </h1>
        <p className="mt-2 text-sm text-muted">
          {isLogin ? t("auth.loginSubtitle") : t("auth.registerSubtitle")}
        </p>

        <form onSubmit={onSubmit} className="mt-8 space-y-4">
          {!isLogin && (
            <div className="space-y-1.5">
              <Label htmlFor="name">{t("common.name")}</Label>
              <Input
                id="name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                autoComplete="name"
                placeholder="Alex"
              />
            </div>
          )}

          <div className="space-y-1.5">
            <Label htmlFor="email">{t("common.email")}</Label>
            <Input
              id="email"
              type="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              autoComplete="email"
              placeholder="you@studio.com"
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="password">{t("common.password")}</Label>
            <Input
              id="password"
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete={isLogin ? "current-password" : "new-password"}
            />
            {!isLogin && <p className="text-xs text-muted/70">{t("auth.passwordHint")}</p>}
          </div>

          {error && (
            <p className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
              {error}
            </p>
          )}

          <Button type="submit" size="lg" className="w-full" disabled={submitting}>
            {submitting
              ? t("common.loading")
              : isLogin
                ? t("auth.submitLogin")
                : t("auth.submitRegister")}
          </Button>
        </form>

        <p className="mt-6 text-sm text-muted">
          {isLogin ? t("auth.noAccount") : `${t("auth.haveAccount")} `}
          {isLogin && " "}
          <Link
            href={isLogin ? "/register" : "/login"}
            className="font-medium text-accent hover:text-accent-soft"
          >
            {isLogin ? t("common.signUp") : t("common.signIn")}
          </Link>
        </p>
      </div>
    </div>
  );
}

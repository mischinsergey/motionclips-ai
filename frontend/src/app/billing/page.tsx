"use client";

import { Coins, Loader2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/app-shell";
import { Badge } from "@/components/ui/badge";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/client";
import { formatDate } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { UsageSummary } from "@/lib/types";

const STATUS_TONE: Record<string, "positive" | "accent" | "danger" | "neutral"> = {
  charged: "positive",
  reserved: "accent",
  refunded: "neutral",
  failed: "danger",
};

export default function BillingPage() {
  const { t } = useI18n();
  const { workspace } = useAuth();
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!workspace) return;
    setLoading(true);
    try {
      setUsage(await api.usage.get(workspace.id));
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setLoading(false);
    }
  }, [workspace, t]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <AppShell>
      <div className="mb-8">
        <h1 className="text-2xl font-semibold tracking-tight">{t("billing.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("billing.subtitle")}</p>
      </div>

      {error && (
        <div className="mb-6 rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
          {error}
        </div>
      )}

      {loading || !usage ? (
        <div className="skeleton h-48 rounded-xl" />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { key: "billing.balance", value: usage.balance, tone: "accent" as const },
              { key: "billing.available", value: usage.available, tone: "positive" as const },
              { key: "billing.reserved", value: usage.reserved, tone: "neutral" as const },
              { key: "billing.charged", value: usage.charged_total, tone: "neutral" as const },
            ].map((item) => (
              <Card key={item.key} className="flex items-center gap-3">
                <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-elevated text-accent">
                  <Coins size={16} />
                </span>
                <div>
                  <p className="text-xs text-muted">{t(item.key)}</p>
                  <p className="text-xl font-semibold tabular-nums">{item.value}</p>
                </div>
              </Card>
            ))}
          </div>

          <Card>
            <CardHeader>
              <div>
                <CardTitle>{t("billing.byOperation")}</CardTitle>
                <CardDescription>{t("billing.hint")}</CardDescription>
              </div>
              <Loader2
                size={15}
                className={loading ? "animate-spin text-muted" : "hidden"}
              />
            </CardHeader>
            {Object.keys(usage.by_operation).length === 0 ? (
              <p className="py-4 text-center text-sm text-muted">{t("billing.empty")}</p>
            ) : (
              <ul className="space-y-1 text-sm">
                {Object.entries(usage.by_operation).map(([operation, credits]) => (
                  <li key={operation} className="flex items-center justify-between py-1">
                    <span className="font-mono text-xs text-muted">{operation}</span>
                    <span className="tabular-nums">{credits}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("billing.recent")}</CardTitle>
            </CardHeader>
            {usage.recent.length === 0 ? (
              <p className="py-4 text-center text-sm text-muted">{t("billing.empty")}</p>
            ) : (
              <ul className="divide-y divide-line/60">
                {usage.recent.map((entry) => (
                  <li key={entry.id} className="flex flex-wrap items-center gap-3 py-2">
                    <span className="font-mono text-xs text-muted">{entry.operation}</span>
                    <Badge tone={STATUS_TONE[entry.status] ?? "neutral"}>{entry.status}</Badge>
                    <span className="text-xs text-muted">
                      {t("billing.reservedShort")}: {entry.reserved}
                      {entry.charged ? ` · ${t("billing.chargedShort")}: ${entry.charged}` : ""}
                    </span>
                    {entry.created_at && (
                      <span className="ml-auto text-[11px] text-muted/60">
                        {formatDate(entry.created_at)}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}
    </AppShell>
  );
}

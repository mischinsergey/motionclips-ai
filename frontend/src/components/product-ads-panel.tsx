"use client";

import { Download, Film, Loader2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { API_BASE } from "@/lib/api";
import { api } from "@/lib/client";
import { formatBytes, formatDuration } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { ExportRecord } from "@/lib/types";

/** Готовые рекламные ролики товара: здесь появляется результат рендера. */
export function ProductAdsPanel({ productId }: { productId: string }) {
  const { t } = useI18n();
  const [records, setRecords] = useState<ExportRecord[]>([]);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setRecords(await api.products.exports(productId));
    } catch {
      setRecords([]);
    }
  }, [productId]);

  useEffect(() => {
    void load();
    const timer = setInterval(() => void load(), 4000);
    return () => clearInterval(timer);
  }, [load]);

  async function download(record: ExportRecord) {
    setBusy(record.id);
    try {
      const granted = await api.exports.downloadUrl(record.id);
      const href = granted.url.startsWith("http") ? granted.url : `${API_BASE}${granted.url}`;
      window.open(href, "_blank", "noopener");
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>{t("productAds.title")}</CardTitle>
          <CardDescription>
            {records.length > 0 ? t("productAds.hint") : t("productAds.empty")}
          </CardDescription>
        </div>
        <Film size={18} className="text-accent" />
      </CardHeader>

      <ul className="divide-y divide-line/60">
        {records.map((record) => (
          <li key={record.id} className="flex flex-wrap items-center gap-3 py-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-elevated text-muted">
              <Film size={15} />
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm text-ink">{record.title || record.id}</p>
              <p className="text-[11px] text-muted">
                {record.width}×{record.height} · {formatDuration(record.duration_ms)} ·{" "}
                {formatBytes(record.file_size)}
              </p>
            </div>
            <Button
              size="sm"
              variant="outline"
              disabled={busy === record.id}
              onClick={() => void download(record)}
            >
              {busy === record.id ? (
                <Loader2 size={13} className="animate-spin" />
              ) : (
                <Download size={13} />
              )}
              {t("exports.download")}
            </Button>
          </li>
        ))}
        {records.length === 0 && (
          <li className="py-4 text-center text-sm text-muted">{t("productAds.empty")}</li>
        )}
      </ul>
    </Card>
  );
}

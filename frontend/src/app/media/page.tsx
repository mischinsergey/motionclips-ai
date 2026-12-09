"use client";

import { Download, FileAudio, FileImage, FileVideo, Trash2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/lib/auth";
import { API_BASE } from "@/lib/api";
import { api } from "@/lib/client";
import { formatBytes, formatDate, formatDuration } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { Asset } from "@/lib/types";

function iconFor(type: string) {
  if (type.includes("video") || type === "output") return FileVideo;
  if (type.includes("audio")) return FileAudio;
  return FileImage;
}

export default function MediaLibraryPage() {
  const { t } = useI18n();
  const { workspace } = useAuth();
  const [assets, setAssets] = useState<Asset[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!workspace) return;
    setLoading(true);
    try {
      setAssets(await api.assets.listForWorkspace(workspace.id));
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

  async function download(asset: Asset) {
    const granted = await api.assets.accessUrl(asset.id);
    const href = granted.url.startsWith("http") ? granted.url : `${API_BASE}${granted.url}`;
    window.open(href, "_blank", "noopener");
  }

  async function remove(asset: Asset) {
    await api.assets.remove(asset.id);
    await load();
  }

  return (
    <AppShell>
      <div className="mb-8">
        <h1 className="text-2xl font-semibold tracking-tight">{t("media.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("media.subtitle")}</p>
      </div>

      {error && (
        <div className="mb-6 rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
          {error}
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle>{t("media.title")}</CardTitle>
          <CardDescription>{assets.length}</CardDescription>
        </CardHeader>

        {loading ? (
          <div className="space-y-2">
            {[0, 1, 2].map((index) => (
              <div key={index} className="skeleton h-14 rounded-lg" />
            ))}
          </div>
        ) : assets.length === 0 ? (
          <p className="py-8 text-center text-sm text-muted">{t("media.empty")}</p>
        ) : (
          <ul className="divide-y divide-line/60">
            {assets.map((asset) => {
              const Icon = iconFor(asset.asset_type);
              return (
                <li key={asset.id} className="flex flex-wrap items-center gap-3 py-3">
                  <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-elevated text-muted">
                    <Icon size={16} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm text-ink">{asset.original_filename}</p>
                    <p className="text-[11px] text-muted">
                      {asset.asset_type} · {formatBytes(asset.size_bytes)}
                      {asset.duration_ms ? ` · ${formatDuration(asset.duration_ms)}` : ""}
                      {asset.width && asset.height ? ` · ${asset.width}×${asset.height}` : ""}
                      {" · "}
                      {formatDate(asset.created_at)}
                    </p>
                  </div>
                  <Badge
                    tone={
                      asset.status === "ready"
                        ? "positive"
                        : asset.status === "rejected"
                          ? "danger"
                          : "neutral"
                    }
                  >
                    {asset.status}
                  </Badge>
                  {asset.project_id ? (
                    <Link
                      href={`/projects/${asset.project_id}`}
                      className="text-xs text-accent hover:text-accent-soft"
                    >
                      {t("media.project")}
                    </Link>
                  ) : (
                    <span className="text-xs text-muted/60">{t("media.unattached")}</span>
                  )}
                  <Button
                    size="icon"
                    variant="ghost"
                    aria-label={t("media.delete")}
                    onClick={() => void remove(asset)}
                  >
                    <Trash2 size={14} />
                  </Button>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
    </AppShell>
  );
}

"use client";

import { AlertTriangle, CheckCircle2, FileVideo } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, ApiError, uploadPart } from "@/lib/client";
import { cn, formatBytes, formatDuration } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import { readTokens } from "@/lib/storage";
import type { Asset } from "@/lib/types";

interface Props {
  workspaceId: string;
  projectId: string;
  asset: Asset | null;
  onUploaded: (asset: Asset) => void;
}

export function UploadPanel({ workspaceId, projectId, asset, onUploaded }: Props) {
  const { t } = useI18n();
  const inputRef = useRef<HTMLInputElement>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filename, setFilename] = useState<string | null>(null);

  async function handleFile(file: File) {
    setError(null);
    setFilename(file.name);
    setProgress(0);
    const tokens = readTokens();
    if (!tokens) {
      setError(t("error.unauthorized"));
      setProgress(null);
      return;
    }

    try {
      const plan = await api.assets.initiate({
        workspace_id: workspaceId,
        project_id: projectId,
        asset_type: "source_video",
        filename: file.name,
        mime_type: file.type || "video/mp4",
        size_bytes: file.size,
      });

      let uploaded = 0;
      for (const part of plan.parts) {
        const start = (part.part_number - 1) * plan.part_size_bytes;
        const chunk = file.slice(start, start + plan.part_size_bytes);
        await uploadPart(part.url, chunk, tokens.access_token, (size) => {
          uploaded += size;
          setProgress(Math.round((uploaded / file.size) * 100));
        });
      }

      const completed = await api.assets.complete(plan.upload_id);
      onUploaded(completed);
      setProgress(null);
    } catch (caught) {
      if (caught instanceof ApiError) setError(caught.message);
      else setError(t("error.generic"));
      setProgress(null);
    }
  }

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>{t("project.upload.title")}</CardTitle>
          <CardDescription>{t("project.upload.hint")}</CardDescription>
        </div>
        <FileVideo size={18} className="text-muted" />
      </CardHeader>

      {asset?.status === "ready" ? (
        <div className="rounded-lg border border-positive/30 bg-positive/10 px-4 py-3">
          <p className="flex items-center gap-2 text-sm font-medium text-positive">
            <CheckCircle2 size={15} />
            {t("project.upload.ready")}
          </p>
          <p className="mt-1 text-xs text-muted">
            {asset.original_filename} · {formatDuration(asset.duration_ms)} ·{" "}
            {asset.width}×{asset.height} · {formatBytes(asset.size_bytes)}
          </p>
          {asset.warnings.length > 0 && (
            <ul className="mt-2 space-y-1">
              {asset.warnings.map((warning) => (
                <li key={warning.code} className="flex items-start gap-1.5 text-xs text-accent-soft">
                  <AlertTriangle size={13} className="mt-0.5 shrink-0" />
                  {warning.message}
                </li>
              ))}
            </ul>
          )}
          <Button variant="ghost" size="sm" className="mt-3" onClick={() => inputRef.current?.click()}>
            {t("project.upload.choose")}
          </Button>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          className={cn(
            "flex w-full flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-line px-6 py-10",
            "text-sm text-muted transition-colors hover:border-accent/50 hover:text-ink",
          )}
          disabled={progress !== null}
        >
          <FileVideo size={22} />
          {progress === null ? t("project.upload.choose") : `${t("project.upload.uploading")} ${progress}%`}
          {filename && <span className="text-xs text-muted/70">{filename}</span>}
        </button>
      )}

      {progress !== null && (
        <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-elevated">
          <div
            className="h-full rounded-full bg-accent transition-all"
            style={{ width: `${progress}%` }}
          />
        </div>
      )}

      {asset?.status === "rejected" && (
        <p className="mt-3 rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-xs text-danger">
          {asset.failure_message ?? t("error.generic")}
        </p>
      )}

      {error && (
        <p className="mt-3 rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-xs text-danger">
          {error}
        </p>
      )}

      <input
        ref={inputRef}
        type="file"
        accept="video/mp4,video/quicktime,video/webm"
        className="hidden"
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) void handleFile(file);
        }}
      />
    </Card>
  );
}

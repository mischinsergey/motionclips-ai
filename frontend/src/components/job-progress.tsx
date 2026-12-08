"use client";

import { AlertTriangle, Loader2 } from "lucide-react";

import { useI18n } from "@/lib/i18n";
import type { JobStatus } from "@/lib/types";

export interface JobState {
  id: string;
  taskType: string;
  status: JobStatus;
  progress: number;
  message: string | null;
  errorMessage: string | null;
}

export function JobProgress({ job }: { job: JobState | null }) {
  const { t } = useI18n();
  if (!job) return null;

  const active = job.status === "queued" || job.status === "running";
  const failed = job.status === "failed" || job.status === "cancelled";

  return (
    <div className="rounded-xl border border-line bg-surface px-4 py-3">
      <div className="flex items-center gap-2 text-sm">
        {active ? (
          <Loader2 size={15} className="animate-spin text-accent" />
        ) : failed ? (
          <AlertTriangle size={15} className="text-danger" />
        ) : (
          <span className="h-2 w-2 rounded-full bg-positive" />
        )}
        <span className="font-medium">{t(`job.${job.status}`)}</span>
        <span className="text-muted">· {job.taskType}</span>
        <span className="ml-auto text-xs text-muted">{job.progress}%</span>
      </div>

      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-elevated">
        <div
          className={
            failed
              ? "h-full rounded-full bg-danger transition-all"
              : "h-full rounded-full bg-accent transition-all"
          }
          style={{ width: `${Math.max(4, job.progress)}%` }}
        />
      </div>

      {job.message && <p className="mt-2 text-xs text-muted">{job.message}</p>}
      {job.errorMessage && <p className="mt-2 text-xs text-danger">{job.errorMessage}</p>}
    </div>
  );
}

"use client";

import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { formatDate } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { Project } from "@/lib/types";

const STATUS_TONE: Record<string, "neutral" | "accent" | "positive" | "danger"> = {
  draft: "neutral",
  processing: "accent",
  ready: "positive",
  failed: "danger",
  archived: "neutral",
};

export function ProjectCard({ project }: { project: Project }) {
  const { t } = useI18n();
  const workflow =
    project.workflow_type === "repurpose" ? t("workflow.repurpose.name") : t("workflow.productAds.name");

  return (
    <Link href={`/projects/${project.id}`} className="block">
      <Card className="h-full transition-colors hover:border-accent/50">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="line-clamp-2 text-sm font-semibold text-ink">{project.title}</h3>
            <p className="mt-1 text-xs text-muted">{workflow}</p>
          </div>
          <Badge tone={STATUS_TONE[project.status] ?? "neutral"}>{project.status}</Badge>
        </div>
        <p className="mt-4 text-xs text-muted/70">{formatDate(project.created_at)}</p>
      </Card>
    </Link>
  );
}

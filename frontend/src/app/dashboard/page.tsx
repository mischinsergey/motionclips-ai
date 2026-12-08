"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { AppShell } from "@/components/app-shell";
import { ProjectCard } from "@/components/project-card";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/client";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { Project } from "@/lib/types";

type Filter = "all" | "repurpose" | "product_ads" | "processing" | "completed" | "failed";

const FILTERS: { id: Filter; key: string }[] = [
  { id: "all", key: "filter.all" },
  { id: "repurpose", key: "filter.repurpose" },
  { id: "product_ads", key: "filter.productAds" },
  { id: "processing", key: "filter.processing" },
  { id: "completed", key: "filter.completed" },
  { id: "failed", key: "filter.failed" },
];

export default function DashboardPage() {
  const { t } = useI18n();
  const { workspace } = useAuth();
  const [projects, setProjects] = useState<Project[]>([]);
  const [filter, setFilter] = useState<Filter>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!workspace) return;
    setLoading(true);
    try {
      setProjects(await api.projects.list(workspace.id));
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

  const visible = useMemo(() => {
    switch (filter) {
      case "repurpose":
        return projects.filter((project) => project.workflow_type === "repurpose");
      case "product_ads":
        return projects.filter((project) => project.workflow_type === "product_ads");
      case "processing":
        return projects.filter((project) => project.status === "processing");
      case "completed":
        return projects.filter((project) => project.status === "ready");
      case "failed":
        return projects.filter((project) => project.status === "failed");
      default:
        return projects;
    }
  }, [projects, filter]);

  return (
    <AppShell>
      <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{t("dashboard.title")}</h1>
          <p className="mt-1 text-sm text-muted">{t("dashboard.subtitle")}</p>
        </div>
        <Button asChild>
          <Link href="/projects/new">
            <Plus size={16} />
            {t("dashboard.newProject")}
          </Link>
        </Button>
      </div>

      <div className="mb-6 flex flex-wrap gap-2">
        {FILTERS.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setFilter(item.id)}
            className={cn(
              "rounded-full border px-3 py-1 text-xs font-medium transition-colors",
              filter === item.id
                ? "border-accent/60 bg-accent/15 text-accent-soft"
                : "border-line text-muted hover:text-ink",
            )}
          >
            {t(item.key)}
          </button>
        ))}
      </div>

      {error && (
        <div className="mb-6 rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2].map((index) => (
            <div key={index} className="skeleton h-32 rounded-xl" />
          ))}
        </div>
      ) : visible.length === 0 ? (
        <div className="rounded-xl border border-dashed border-line px-6 py-16 text-center">
          <h2 className="text-base font-semibold">{t("dashboard.empty.title")}</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-muted">{t("dashboard.empty.body")}</p>
          <Button asChild className="mt-6">
            <Link href="/projects/new">
              <Plus size={16} />
              {t("dashboard.newProject")}
            </Link>
          </Button>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {visible.map((project) => (
            <ProjectCard key={project.id} project={project} />
          ))}
        </div>
      )}
    </AppShell>
  );
}

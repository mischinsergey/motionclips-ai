"use client";

import { Film } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/client";
import { useI18n } from "@/lib/i18n";

export default function NewProjectPage() {
  const { t } = useI18n();
  const { workspace } = useAuth();
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function create() {
    if (!workspace) return;
    setSubmitting(true);
    setError(null);
    try {
      const project = await api.projects.create({
        workspace_id: workspace.id,
        workflow_type: "repurpose",
        title: title.trim() || "Untitled podcast",
      });
      router.push(`/projects/${project.id}`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
      setSubmitting(false);
    }
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl">
        <h1 className="text-2xl font-semibold tracking-tight">{t("workflow.new.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("workflow.new.subtitle")}</p>

        <div className="mt-8 rounded-xl border border-accent bg-accent/10 p-5">
          <Film size={20} className="text-accent" />
          <p className="mt-3 text-sm font-semibold">{t("workflow.repurpose.name")}</p>
          <p className="mt-1 text-xs text-muted">{t("workflow.repurpose.desc")}</p>
        </div>

        <div className="mt-8 space-y-1.5">
          <Label htmlFor="title">{t("workflow.projectName")}</Label>
          <Input
            id="title"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="Podcast #42"
            maxLength={200}
          />
        </div>

        {error && (
          <p className="mt-4 rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
            {error}
          </p>
        )}

        <div className="mt-6 flex gap-3">
          <Button onClick={create} disabled={submitting || !workspace}>
            {submitting ? t("common.loading") : t("workflow.create")}
          </Button>
          <Button variant="ghost" onClick={() => router.back()}>
            {t("common.back")}
          </Button>
        </div>
      </div>
    </AppShell>
  );
}

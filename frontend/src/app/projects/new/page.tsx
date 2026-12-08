"use client";

import { Film, Megaphone } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/client";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";

type Workflow = "repurpose" | "product_ads";

export default function NewProjectPage() {
  const { t } = useI18n();
  const { workspace } = useAuth();
  const router = useRouter();
  const [workflow, setWorkflow] = useState<Workflow>("repurpose");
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
        workflow_type: workflow,
        title: title.trim() || (workflow === "repurpose" ? "Untitled podcast" : "Untitled ad"),
      });
      router.push(`/projects/${project.id}`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
      setSubmitting(false);
    }
  }

  const options: { id: Workflow; icon: typeof Film; name: string; description: string }[] = [
    {
      id: "repurpose",
      icon: Film,
      name: t("workflow.repurpose.name"),
      description: t("workflow.repurpose.desc"),
    },
    {
      id: "product_ads",
      icon: Megaphone,
      name: t("workflow.productAds.name"),
      description: t("workflow.productAds.desc"),
    },
  ];

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl">
        <h1 className="text-2xl font-semibold tracking-tight">{t("workflow.new.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("workflow.new.subtitle")}</p>

        <div className="mt-8 grid gap-4 sm:grid-cols-2">
          {options.map((option) => {
            const Icon = option.icon;
            const active = workflow === option.id;
            const disabled = option.id === "product_ads";
            return (
              <button
                key={option.id}
                type="button"
                disabled={disabled}
                onClick={() => setWorkflow(option.id)}
                className={cn(
                  "rounded-xl border p-5 text-left transition-colors",
                  active ? "border-accent bg-accent/10" : "border-line bg-surface hover:border-line",
                  disabled && "cursor-not-allowed opacity-50",
                )}
              >
                <Icon size={20} className={active ? "text-accent" : "text-muted"} />
                <p className="mt-3 text-sm font-semibold">{option.name}</p>
                <p className="mt-1 text-xs text-muted">{option.description}</p>
                {disabled && (
                  <p className="mt-3 text-[11px] uppercase tracking-wide text-muted/60">
                    Next stage
                  </p>
                )}
              </button>
            );
          })}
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

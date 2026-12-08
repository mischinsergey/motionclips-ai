"use client";

import { Check, Pencil, X } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { api } from "@/lib/client";
import { formatTimecode } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { Segment, Transcript } from "@/lib/types";

export function TranscriptPanel({
  transcript,
  onSegmentSaved,
}: {
  transcript: Transcript | null;
  onSegmentSaved: (segment: Segment) => void;
}) {
  const { t } = useI18n();
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [saving, setSaving] = useState(false);

  async function save(segment: Segment) {
    setSaving(true);
    try {
      const updated = await api.repurpose.updateSegment(segment.id, draft.trim());
      onSegmentSaved(updated);
      setEditing(null);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>{t("project.transcript.title")}</CardTitle>
          <CardDescription>
            {transcript
              ? `${transcript.language.toUpperCase()} · ${transcript.word_count} ${t("project.transcript.words")} · ${transcript.model_name}`
              : t("project.transcript.empty")}
          </CardDescription>
        </div>
      </CardHeader>

      {transcript && (
        <div className="max-h-[420px] space-y-3 overflow-y-auto pr-1">
          {transcript.segments.map((segment) => (
            <div key={segment.id} className="group rounded-lg border border-line/60 px-3 py-2">
              <div className="flex items-center gap-2 text-[11px] tabular-nums text-muted/70">
                <span>{formatTimecode(segment.start_ms)}</span>
                <span>–</span>
                <span>{formatTimecode(segment.end_ms)}</span>
                {segment.is_edited && (
                  <span className="rounded bg-accent/15 px-1.5 py-0.5 text-accent-soft">
                    {t("project.segment.edited")}
                  </span>
                )}
                {editing !== segment.id && (
                  <button
                    type="button"
                    className="ml-auto flex items-center gap-1 opacity-0 transition-opacity hover:text-ink group-hover:opacity-100"
                    onClick={() => {
                      setEditing(segment.id);
                      setDraft(segment.text);
                    }}
                  >
                    <Pencil size={12} />
                    {t("project.segment.edit")}
                  </button>
                )}
              </div>

              {editing === segment.id ? (
                <div className="mt-2 space-y-2">
                  <Textarea
                    value={draft}
                    rows={3}
                    onChange={(event) => setDraft(event.target.value)}
                  />
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      disabled={saving || !draft.trim()}
                      onClick={() => void save(segment)}
                    >
                      <Check size={14} />
                      {t("project.segment.save")}
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>
                      <X size={14} />
                      {t("common.cancel")}
                    </Button>
                    {segment.original_text !== segment.text && (
                      <span className="text-[11px] text-muted/60">
                        {t("project.segment.original")}: {segment.original_text.slice(0, 60)}
                      </span>
                    )}
                  </div>
                </div>
              ) : (
                <p className="mt-1 text-sm leading-relaxed text-ink/90">{segment.text}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

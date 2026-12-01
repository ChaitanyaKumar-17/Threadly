"use client";

import { Save } from "lucide-react";

import { cn } from "@/lib/utils";

interface DraftEditorProps {
  text: string;
  isDirty: boolean;
  isSaving: boolean;
  readOnly?: boolean;
  onChange: (value: string) => void;
  onSaveEdit: () => void;
}

export function DraftEditor({
  text,
  isDirty,
  isSaving,
  readOnly = false,
  onChange,
  onSaveEdit,
}: DraftEditorProps) {
  const count = text.length;
  const counterClass =
    count >= 3000
      ? "text-[var(--danger)] font-semibold"
      : count >= 2700
        ? "text-[var(--gold)] font-semibold"
        : "text-[var(--text-muted)]";

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <label className="text-xs font-medium text-[var(--text-muted)]">
          Draft text (plain text · LinkedIn max 3,000 chars)
        </label>
        <div className="flex items-center gap-3">
          <span className={cn("text-xs tabular-nums", counterClass)}>
            {count} / 3,000
          </span>
          {!readOnly && (
            <button
              type="button"
              disabled={!isDirty || isSaving}
              onClick={onSaveEdit}
              title="Save edit (Ctrl/Cmd+S)"
              className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-2.5 py-1 text-xs font-medium text-[var(--text)] transition hover:border-[var(--gold-border)] hover:text-[var(--gold)] disabled:opacity-40"
            >
              <Save className="h-3 w-3" />
              {isSaving ? "Saving..." : "Save edit"}
            </button>
          )}
        </div>
      </div>

      <textarea
        rows={11}
        readOnly={readOnly}
        value={text}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Draft text..."
        className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3.5 text-sm leading-relaxed text-[var(--text)] outline-none focus:border-[var(--accent)]"
      />

      {count > 3000 && (
        <p className="text-xs text-[var(--danger)]">
          This draft exceeds LinkedIn&apos;s 3,000-character limit by {count - 3000} characters.
        </p>
      )}
    </div>
  );
}

"use client";

import { Loader2, Save } from "lucide-react";

import { cn } from "@/lib/utils";

interface DraftEditorProps {
  text: string;
  isDirty: boolean;
  isSaving: boolean;
  isLoading?: boolean;
  loadingLabel?: string;
  readOnly?: boolean;
  onChange: (value: string) => void;
  onSelectionChange?: (selectedText: string) => void;
  onSaveEdit: () => void;
}

export function DraftEditor({
  text,
  isDirty,
  isSaving,
  isLoading = false,
  loadingLabel = "Updating draft...",
  readOnly = false,
  onChange,
  onSelectionChange,
  onSaveEdit,
}: DraftEditorProps) {
  const count = text.length;
  const counterClass =
    count >= 3000
      ? "text-[var(--danger)] font-semibold"
      : count >= 2700
        ? "text-[var(--gold)] font-semibold"
        : "text-[var(--text-muted)]";

  const handleSelect = (el: HTMLTextAreaElement) => {
    if (!onSelectionChange) return;
    const start = el.selectionStart ?? 0;
    const end = el.selectionEnd ?? 0;
    const selected = end > start ? el.value.slice(start, end).trim() : "";
    onSelectionChange(selected);
  };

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
              disabled={!isDirty || isSaving || isLoading}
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

      <div className="relative">
        <textarea
          rows={11}
          readOnly={readOnly || isLoading}
          value={text}
          onChange={(e) => onChange(e.target.value)}
          onSelect={(e) => handleSelect(e.currentTarget)}
          onMouseUp={(e) => handleSelect(e.currentTarget)}
          onKeyUp={(e) => handleSelect(e.currentTarget)}
          placeholder="Draft text..."
          className={cn(
            "w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3.5 text-sm leading-relaxed text-[var(--text)] outline-none transition focus:border-[var(--accent)]",
            isLoading && "pointer-events-none select-none opacity-45"
          )}
        />

        {isLoading && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 rounded-xl bg-[var(--bg)]/45">
            <Loader2 className="h-7 w-7 animate-spin text-[var(--gold)]" />
            <span className="rounded-full border border-[var(--gold-border)] bg-[var(--surface)] px-3 py-1 text-xs font-medium text-[var(--gold)] shadow-sm">
              {loadingLabel}
            </span>
          </div>
        )}
      </div>

      {count > 3000 && (
        <p className="text-xs text-[var(--danger)]">
          This draft exceeds LinkedIn&apos;s 3,000-character limit by {count - 3000} characters.
        </p>
      )}
    </div>
  );
}

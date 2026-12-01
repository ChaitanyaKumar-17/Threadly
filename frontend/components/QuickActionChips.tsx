"use client";

import type { ThreadMode } from "@/lib/types";

interface QuickActionChipsProps {
  mode: ThreadMode;
  hasPendingDraft: boolean;
  disabled: boolean;
  onSelect: (prompt: string, submitImmediately: boolean) => void;
}

export function QuickActionChips({
  mode,
  hasPendingDraft,
  disabled,
  onSelect,
}: QuickActionChipsProps) {
  const chips: Array<{ label: string; prompt: string; immediate: boolean }> = hasPendingDraft
    ? [
        { label: "Shorter", prompt: "Make it shorter and punchier", immediate: true },
        { label: "More technical", prompt: "Make it more technical with concrete implementation details", immediate: true },
        { label: "Stronger hook", prompt: "Rewrite the opening hook to be sharper under 12 words", immediate: true },
        { label: "Research again", prompt: "Find fresher sources and update the post", immediate: true },
      ]
    : [
        { label: "Write a post about…", prompt: "Write a LinkedIn post about ", immediate: false },
        ...(mode === "series"
          ? [{ label: "Next day", prompt: "Next day", immediate: true }]
          : []),
        { label: "Hook ideas", prompt: "What hooks work well for technical LinkedIn posts?", immediate: true },
      ];

  return (
    <div className="flex flex-wrap gap-1.5">
      {chips.map((chip) => (
        <button
          key={chip.label}
          type="button"
          disabled={disabled}
          onClick={() => onSelect(chip.prompt, chip.immediate)}
          className="rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1 text-xs font-medium text-[var(--text-muted)] transition hover:border-[var(--gold-border)] hover:text-[var(--gold)] disabled:opacity-50"
        >
          {chip.label}
        </button>
      ))}
    </div>
  );
}

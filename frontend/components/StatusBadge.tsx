"use client";

import { cn } from "@/lib/utils";

interface StatusBadgeProps {
  status: string;
  className?: string;
}

const STATUS_STYLES: Record<string, { label: string; classes: string }> = {
  planned: {
    label: "Planned",
    classes: "border-[var(--border)] bg-[var(--bg)] text-[var(--text-muted)]",
  },
  researching: {
    label: "Researching",
    classes: "border-[var(--border)] bg-[var(--accent-soft)] text-[var(--accent)]",
  },
  drafting: {
    label: "Drafting",
    classes: "border-[var(--border)] bg-[var(--accent-soft)] text-[var(--accent)]",
  },
  in_review: {
    label: "In review",
    classes: "border-[var(--gold-border)] bg-[var(--gold-soft)] text-[var(--gold)]",
  },
  approved: {
    label: "Approved",
    classes: "border-[var(--accent)]/40 bg-[var(--accent-soft)] text-[var(--accent)]",
  },
  published: {
    label: "Published",
    classes: "border-[var(--gold-border)] bg-[var(--accent)] text-[var(--accent-foreground)]",
  },
  rejected: {
    label: "Rejected",
    classes: "border-[var(--danger)]/40 bg-red-500/10 text-[var(--danger)]",
  },
  failed: {
    label: "Failed",
    classes: "border-[var(--danger)]/40 bg-red-500/10 text-[var(--danger)]",
  },
};

export function StatusBadge({ status, className }: StatusBadgeProps) {
  const cfg = STATUS_STYLES[status] ?? {
    label: status,
    classes: "border-[var(--border)] bg-[var(--bg)] text-[var(--text-muted)]",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium",
        cfg.classes,
        className
      )}
    >
      {cfg.label}
    </span>
  );
}

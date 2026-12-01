"use client";

import { AlertTriangle, CheckCircle2 } from "lucide-react";

interface CritiquePanelProps {
  critique?: { passed: boolean; issues: string[] } | null;
}

export function CritiquePanel({ critique }: CritiquePanelProps) {
  if (!critique) return null;

  if (critique.passed && critique.issues.length === 0) {
    return (
      <div className="flex items-center gap-2 rounded-xl border border-[var(--border)] bg-[var(--accent-soft)] px-3.5 py-2.5 text-xs text-[var(--accent)]">
        <CheckCircle2 className="h-4 w-4 shrink-0" />
        <span>All quality & LinkedIn formatting checks passed.</span>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-[var(--gold-border)] bg-[var(--gold-soft)] p-3.5">
      <div className="mb-1.5 flex items-center gap-2 text-xs font-semibold text-[var(--gold)]">
        <AlertTriangle className="h-4 w-4 shrink-0" />
        <span>Critique warnings</span>
      </div>
      <ul className="list-disc space-y-1 pl-5 text-xs text-[var(--text)]">
        {critique.issues.map((issue, idx) => (
          <li key={idx}>{issue}</li>
        ))}
      </ul>
    </div>
  );
}

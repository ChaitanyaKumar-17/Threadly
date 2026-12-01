"use client";

import { useMemo, useState } from "react";
import { History, RotateCcw } from "lucide-react";

import type { DraftItem } from "@/lib/types";
import { cn } from "@/lib/utils";

interface VersionHistoryProps {
  drafts: DraftItem[];
  currentEditorText: string;
  onRestore: (text: string) => void;
}

interface DiffLine {
  type: "same" | "add" | "del";
  text: string;
}

function computeLineDiff(oldText: string, newText: string): DiffLine[] {
  const a = oldText.split("\n");
  const b = newText.split("\n");
  const m = a.length;
  const n = b.length;

  // Simple LCS table for short LinkedIn posts
  const dp: number[][] = Array.from({ length: m + 1 }, () =>
    Array<number>(n + 1).fill(0)
  );
  for (let i = m - 1; i >= 0; i--) {
    for (let j = n - 1; j >= 0; j--) {
      if (a[i] === b[j]) {
        dp[i][j] = dp[i + 1][j + 1] + 1;
      } else {
        dp[i][j] = Math.max(dp[i + 1][j], dp[i][j + 1]);
      }
    }
  }

  const result: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      result.push({ type: "same", text: a[i] });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      result.push({ type: "del", text: a[i] });
      i++;
    } else {
      result.push({ type: "add", text: b[j] });
      j++;
    }
  }
  while (i < m) {
    result.push({ type: "del", text: a[i++] });
  }
  while (j < n) {
    result.push({ type: "add", text: b[j++] });
  }
  return result;
}

export function VersionHistory({
  drafts,
  currentEditorText,
  onRestore,
}: VersionHistoryProps) {
  const [selectedVersion, setSelectedVersion] = useState<number | null>(
    drafts.length > 0 ? drafts[drafts.length - 1].version : null
  );

  const activeDraft = useMemo(
    () =>
      drafts.find((d) => d.version === selectedVersion) ??
      drafts[drafts.length - 1] ??
      null,
    [drafts, selectedVersion]
  );

  const previousDraft = useMemo(() => {
    if (!activeDraft) return null;
    const idx = drafts.findIndex((d) => d.version === activeDraft.version);
    return idx > 0 ? drafts[idx - 1] : null;
  }, [drafts, activeDraft]);

  const diffLines = useMemo(() => {
    if (!activeDraft) return [];
    const baseline = previousDraft ? previousDraft.text : activeDraft.text;
    return computeLineDiff(baseline, activeDraft.text);
  }, [activeDraft, previousDraft]);

  if (drafts.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-[var(--border)] p-5 text-center text-xs text-[var(--text-muted)]">
        No draft versions recorded yet.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        {[...drafts].reverse().map((draft) => {
          const isSelected = activeDraft?.version === draft.version;
          return (
            <button
              key={draft.id}
              type="button"
              onClick={() => setSelectedVersion(draft.version)}
              className={cn(
                "flex w-full items-start justify-between gap-2 rounded-xl border p-3 text-left text-xs transition",
                isSelected
                  ? "border-[var(--gold-border)] bg-[var(--gold-soft)]"
                  : "border-[var(--border)] bg-[var(--bg)] hover:bg-[var(--surface-hover)]"
              )}
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <History className="h-3.5 w-3.5 text-[var(--gold)]" />
                  <span className="font-semibold">Version {draft.version}</span>
                  <span
                    className={cn(
                      "rounded-md px-1.5 py-0.5 text-[10px] font-medium",
                      draft.origin === "human_edit"
                        ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                        : "bg-[var(--surface)] text-[var(--text-muted)]"
                    )}
                  >
                    {draft.origin === "human_edit" ? "Human edit" : "AI"}
                  </span>
                </div>
                {draft.feedback && (
                  <p className="text-[11px] text-[var(--text-muted)]">
                    Feedback: &ldquo;{draft.feedback}&rdquo;
                  </p>
                )}
              </div>
              <span className="shrink-0 text-[10px] text-[var(--text-muted)]">
                {draft.text.length} chars
              </span>
            </button>
          );
        })}
      </div>

      {activeDraft && (
        <div className="space-y-2 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--text-muted)]">
              {previousDraft
                ? `Diff: v${previousDraft.version} -> v${activeDraft.version}`
                : `Draft v${activeDraft.version}`}
            </span>
            {activeDraft.text !== currentEditorText && (
              <button
                type="button"
                onClick={() => onRestore(activeDraft.text)}
                className="inline-flex items-center gap-1 rounded-lg border border-[var(--gold-border)] bg-[var(--accent-soft)] px-2.5 py-1 text-xs font-medium text-[var(--accent)] transition hover:opacity-90"
              >
                <RotateCcw className="h-3 w-3" />
                Restore this version
              </button>
            )}
          </div>

          <div className="max-h-60 space-y-0.5 overflow-y-auto rounded-lg border border-[var(--border)] bg-[var(--surface)] p-2.5 font-mono text-[11px] leading-relaxed">
            {diffLines.map((line, idx) => (
              <div
                key={idx}
                className={cn(
                  "whitespace-pre-wrap rounded px-1.5 py-0.5",
                  line.type === "add" && "bg-emerald-500/15 text-emerald-400",
                  line.type === "del" && "bg-red-500/15 text-red-400 line-through"
                )}
              >
                <span className="mr-1.5 select-none opacity-60">
                  {line.type === "add" ? "+" : line.type === "del" ? "-" : " "}
                </span>
                {line.text || " "}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

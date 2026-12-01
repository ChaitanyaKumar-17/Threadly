"use client";

import { useEffect, useState } from "react";
import { CalendarDays, X } from "lucide-react";

import type { ConvertToSeriesInput, Thread } from "@/lib/types";

interface ConvertToSeriesDialogProps {
  open: boolean;
  thread: Thread | null;
  isSubmitting: boolean;
  onClose: () => void;
  onConvert: (payload: ConvertToSeriesInput) => Promise<void>;
}

export function ConvertToSeriesDialog({
  open,
  thread,
  isSubmitting,
  onClose,
  onConvert,
}: ConvertToSeriesDialogProps) {
  const [niche, setNiche] = useState("");
  const [audience, setAudience] = useState("");
  const [totalDays, setTotalDays] = useState(100);

  useEffect(() => {
    if (!thread) return;
    setNiche(thread.series_niche || thread.title || "");
    setAudience(thread.series_audience || "");
    setTotalDays(thread.series_total_days || 100);
  }, [thread, open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open || !thread) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!niche.trim()) return;
    await onConvert({
      series_niche: niche.trim(),
      series_audience: audience.trim() || undefined,
      series_total_days: Number(totalDays) || 100,
    });
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        className="w-full max-w-md rounded-2xl border border-[var(--gold-border)] bg-[var(--surface)] p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <CalendarDays className="h-4 w-4 text-[var(--gold)]" />
            <h2 className="text-base font-semibold">Convert thread to Series</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className="rounded-lg p-1 text-[var(--text-muted)] hover:bg-[var(--surface-hover)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="mb-4 text-xs leading-relaxed text-[var(--text-muted)]">
          Keep all existing messages, drafts, and summaries in this thread while enabling
          day numbers, outline planning, and the Series progress bar.
        </p>

        <form onSubmit={handleSubmit} className="space-y-3">
          <div>
            <label className="mb-1 block text-xs text-[var(--text-muted)]">Series niche / topic</label>
            <input
              type="text"
              required
              value={niche}
              onChange={(e) => setNiche(e.target.value)}
              placeholder="e.g. 100 Days of Distributed Systems"
              className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
            />
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div className="col-span-2">
              <label className="mb-1 block text-xs text-[var(--text-muted)]">Target audience</label>
              <input
                type="text"
                value={audience}
                onChange={(e) => setAudience(e.target.value)}
                placeholder="e.g. Backend engineers"
                className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[var(--text-muted)]">Days</label>
              <input
                type="number"
                min={1}
                max={365}
                value={totalDays}
                onChange={(e) => setTotalDays(Number(e.target.value))}
                className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
              />
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-[var(--border)] px-4 py-2 text-xs text-[var(--text-muted)] hover:bg-[var(--surface-hover)]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-4 py-2 text-xs font-medium text-[var(--accent-foreground)] hover:bg-[var(--accent-hover)] disabled:opacity-50"
            >
              {isSubmitting ? "Converting..." : "Convert to Series"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

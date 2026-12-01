"use client";

import { useEffect, useState } from "react";
import { CalendarDays, MessageSquarePlus, Sparkles, X } from "lucide-react";

import type { ThreadCreateInput, ThreadMode } from "@/lib/types";
import { cn } from "@/lib/utils";

interface NewThreadDialogProps {
  open: boolean;
  isSubmitting: boolean;
  onClose: () => void;
  onCreate: (payload: ThreadCreateInput) => Promise<void>;
}

export function NewThreadDialog({
  open,
  isSubmitting,
  onClose,
  onCreate,
}: NewThreadDialogProps) {
  const [mode, setMode] = useState<ThreadMode>("chat");
  const [title, setTitle] = useState("");
  const [tone, setTone] = useState("");
  const [seriesNiche, setSeriesNiche] = useState("");
  const [seriesAudience, setSeriesAudience] = useState("");
  const [seriesTotalDays, setSeriesTotalDays] = useState(100);

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  if (!open) return null;

  const resetAndClose = () => {
    setMode("chat");
    setTitle("");
    setTone("");
    setSeriesNiche("");
    setSeriesAudience("");
    setSeriesTotalDays(100);
    onClose();
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload: ThreadCreateInput =
      mode === "series"
        ? {
            mode: "series",
            title: title.trim() || seriesNiche.trim() || undefined,
            tone: tone.trim() || undefined,
            series_niche: seriesNiche.trim() || undefined,
            series_audience: seriesAudience.trim() || undefined,
            series_total_days: Number(seriesTotalDays) || 100,
          }
        : {
            mode: "chat",
            title: title.trim() || undefined,
            tone: tone.trim() || undefined,
          };

    await onCreate(payload);
    resetAndClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs"
      onClick={resetAndClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="new-thread-title"
        className="w-full max-w-lg rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-5 flex items-center justify-between">
          <div>
            <h2 id="new-thread-title" className="text-lg font-semibold">
              New thread
            </h2>
            <p className="text-xs text-[var(--text-muted)]">
              Every thread has isolated memory and never leaks into other threads.
            </p>
          </div>
          <button
            type="button"
            onClick={resetAndClose}
            aria-label="Close dialog"
            className="rounded-lg p-1.5 text-[var(--text-muted)] transition hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <button
              type="button"
              onClick={() => setMode("chat")}
              className={cn(
                "flex flex-col items-start gap-2 rounded-xl border p-4 text-left transition",
                mode === "chat"
                  ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                  : "border-[var(--border)] bg-[var(--bg)] hover:bg-[var(--surface-hover)]"
              )}
            >
              <div className="flex items-center gap-2 font-medium">
                <MessageSquarePlus className="h-4 w-4 text-[var(--accent)]" />
                <span>Quick post</span>
              </div>
              <p className="text-xs text-[var(--text-muted)]">
                Write any LinkedIn post on any topic, brainstorm ideas, and iterate freely.
              </p>
            </button>

            <button
              type="button"
              onClick={() => setMode("series")}
              className={cn(
                "flex flex-col items-start gap-2 rounded-xl border p-4 text-left transition",
                mode === "series"
                  ? "border-[var(--gold-border)] bg-[var(--gold-soft)]"
                  : "border-[var(--border)] bg-[var(--bg)] hover:bg-[var(--surface-hover)]"
              )}
            >
              <div className="flex items-center gap-2 font-medium">
                <CalendarDays className="h-4 w-4 text-[var(--gold)]" />
                <span>Series</span>
              </div>
              <p className="text-xs text-[var(--text-muted)]">
                N-day campaign with day markers, topic outline, and continuity across days.
              </p>
            </button>
          </div>

          <div className="space-y-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">
                Thread title (optional)
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder={
                  mode === "series"
                    ? "e.g. 100 Days of Agentic AI"
                    : "e.g. Vector DB takeaways"
                }
                className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
              />
            </div>

            {mode === "series" && (
              <div className="space-y-3 rounded-xl border border-[var(--gold-border)] bg-[var(--bg)]/60 p-3.5">
                <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--gold)]">
                  <Sparkles className="h-3.5 w-3.5" />
                  <span>Series configuration</span>
                </div>
                <div>
                  <label className="mb-1 block text-xs text-[var(--text-muted)]">
                    Niche / Topic
                  </label>
                  <input
                    type="text"
                    required
                    value={seriesNiche}
                    onChange={(e) => setSeriesNiche(e.target.value)}
                    placeholder="e.g. Agentic AI Systems in Production"
                    className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-sm outline-none focus:border-[var(--accent)]"
                  />
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-xs text-[var(--text-muted)]">
                      Target audience
                    </label>
                    <input
                      type="text"
                      value={seriesAudience}
                      onChange={(e) => setSeriesAudience(e.target.value)}
                      placeholder="e.g. ML & backend engineers"
                      className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-sm outline-none focus:border-[var(--accent)]"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-[var(--text-muted)]">
                      Total days
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={365}
                      value={seriesTotalDays}
                      onChange={(e) => setSeriesTotalDays(Number(e.target.value))}
                      className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-sm outline-none focus:border-[var(--accent)]"
                    />
                  </div>
                </div>
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">
                Tone override (optional)
              </label>
              <input
                type="text"
                value={tone}
                onChange={(e) => setTone(e.target.value)}
                placeholder="Leave blank to use global default tone"
                className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
              />
            </div>
          </div>

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={resetAndClose}
              className="rounded-xl border border-[var(--border)] px-4 py-2 text-sm text-[var(--text-muted)] transition hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-4 py-2 text-sm font-medium text-[var(--accent-foreground)] transition hover:bg-[var(--accent-hover)] disabled:opacity-50"
            >
              {isSubmitting ? "Creating..." : "Create thread"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import { Brain, SlidersHorizontal, X } from "lucide-react";

import type { Thread } from "@/lib/types";

interface ThreadSettingsDialogProps {
  open: boolean;
  thread: Thread | null;
  isSaving: boolean;
  onClose: () => void;
  onSave: (payload: { tone: string | null; style_guide: string | null }) => Promise<void>;
}

export function ThreadSettingsDialog({
  open,
  thread,
  isSaving,
  onClose,
  onSave,
}: ThreadSettingsDialogProps) {
  const [tone, setTone] = useState("");
  const [styleGuide, setStyleGuide] = useState("");

  useEffect(() => {
    if (!thread) return;
    setTone(thread.tone ?? "");
    setStyleGuide(thread.style_guide ?? "");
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
    await onSave({
      tone: tone.trim() || null,
      style_guide: styleGuide.trim() || null,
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
        className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <SlidersHorizontal className="h-4 w-4 text-[var(--gold)]" />
            <h2 className="text-base font-semibold">Thread Overrides & Memory</h2>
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

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs text-[var(--text-muted)]">
              Thread tone override (blank uses global default)
            </label>
            <input
              type="text"
              value={tone}
              onChange={(e) => setTone(e.target.value)}
              placeholder="e.g. Direct, technical, no fluff"
              className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs text-[var(--text-muted)]">
              Thread style guide override (blank uses global default)
            </label>
            <textarea
              rows={3}
              value={styleGuide}
              onChange={(e) => setStyleGuide(e.target.value)}
              placeholder="e.g. Keep posts under 1,000 characters and use concrete benchmarks."
              className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
            />
          </div>

          <div className="space-y-2 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3.5 text-xs">
            <div className="flex items-center gap-1.5 font-medium text-[var(--gold)]">
              <Brain className="h-3.5 w-3.5" />
              <span>Isolated Memory Summaries</span>
            </div>
            <div>
              <div className="font-medium text-[var(--text-muted)]">Conversation summary</div>
              <p className="mt-0.5 whitespace-pre-wrap text-[var(--text)]">
                {thread.conversation_summary || "No compressed conversation summary yet."}
              </p>
            </div>
            <div className="pt-1">
              <div className="font-medium text-[var(--text-muted)]">Older posts summary</div>
              <p className="mt-0.5 whitespace-pre-wrap text-[var(--text)]">
                {thread.posts_summary || "No compressed post summary yet."}
              </p>
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-[var(--border)] px-4 py-2 text-xs text-[var(--text-muted)] hover:bg-[var(--surface-hover)]"
            >
              Close
            </button>
            <button
              type="submit"
              disabled={isSaving}
              className="rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-4 py-2 text-xs font-medium text-[var(--accent-foreground)] hover:bg-[var(--accent-hover)] disabled:opacity-50"
            >
              {isSaving ? "Saving..." : "Save overrides"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import { ListOrdered, Plus, Sparkles, Trash2, X } from "lucide-react";

import type { OutlineItem } from "@/lib/types";

interface OutlineEditorProps {
  open: boolean;
  totalDays: number;
  initialOutline: OutlineItem[];
  isSaving: boolean;
  isGenerating: boolean;
  onClose: () => void;
  onSave: (items: OutlineItem[]) => Promise<void>;
  onGenerateWithAi: () => void;
}

export function OutlineEditor({
  open,
  totalDays,
  initialOutline,
  isSaving,
  isGenerating,
  onClose,
  onSave,
  onGenerateWithAi,
}: OutlineEditorProps) {
  const [items, setItems] = useState<OutlineItem[]>(initialOutline);

  useEffect(() => {
    setItems(initialOutline);
  }, [initialOutline, open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const handleAddDay = () => {
    const nextDay = items.length > 0 ? Math.max(...items.map((i) => i.day)) + 1 : 1;
    setItems((prev) => [
      ...prev,
      { day: nextDay, topic: `Day ${nextDay} topic`, angle: "" },
    ]);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = items
      .filter((i) => i.topic.trim())
      .map((i, idx) => ({
        day: i.day > 0 ? i.day : idx + 1,
        topic: i.topic.trim(),
        angle: i.angle.trim(),
      }));
    await onSave(cleaned);
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        className="flex max-h-[88vh] w-full max-w-2xl flex-col rounded-2xl border border-[var(--border)] bg-[var(--surface)] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[var(--border)] px-6 py-4">
          <div className="flex items-center gap-2">
            <ListOrdered className="h-4 w-4 text-[var(--gold)]" />
            <h2 className="text-base font-semibold">
              Series Outline ({items.length}/{totalDays} days)
            </h2>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={isGenerating}
              onClick={() => {
                onClose();
                onGenerateWithAi();
              }}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--gold-border)] bg-[var(--gold-soft)] px-3 py-1.5 text-xs font-medium text-[var(--gold)] hover:opacity-90 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Generate with AI
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close outline editor"
              className="rounded-lg p-1 text-[var(--text-muted)] hover:bg-[var(--surface-hover)]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <form onSubmit={handleSave} className="flex min-h-0 flex-1 flex-col">
          <div className="flex-1 space-y-2.5 overflow-y-auto p-5">
            {items.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[var(--border)] p-8 text-center text-xs text-[var(--text-muted)]">
                No outline yet. Click <strong>Generate with AI</strong> or add days manually.
              </div>
            ) : (
              items.map((item, idx) => (
                <div
                  key={`${item.day}-${idx}`}
                  className="grid grid-cols-12 items-start gap-2 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3"
                >
                  <div className="col-span-2">
                    <label className="mb-1 block text-[10px] text-[var(--text-muted)]">Day</label>
                    <input
                      type="number"
                      min={1}
                      value={item.day}
                      onChange={(e) => {
                        const val = Number(e.target.value) || 1;
                        setItems((prev) =>
                          prev.map((row, rIdx) => (rIdx === idx ? { ...row, day: val } : row))
                        );
                      }}
                      className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2 py-1.5 text-xs outline-none focus:border-[var(--accent)]"
                    />
                  </div>
                  <div className="col-span-4">
                    <label className="mb-1 block text-[10px] text-[var(--text-muted)]">Topic</label>
                    <input
                      type="text"
                      required
                      value={item.topic}
                      onChange={(e) => {
                        const val = e.target.value;
                        setItems((prev) =>
                          prev.map((row, rIdx) => (rIdx === idx ? { ...row, topic: val } : row))
                        );
                      }}
                      className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs outline-none focus:border-[var(--accent)]"
                    />
                  </div>
                  <div className="col-span-5">
                    <label className="mb-1 block text-[10px] text-[var(--text-muted)]">Angle</label>
                    <input
                      type="text"
                      value={item.angle}
                      onChange={(e) => {
                        const val = e.target.value;
                        setItems((prev) =>
                          prev.map((row, rIdx) => (rIdx === idx ? { ...row, angle: val } : row))
                        );
                      }}
                      placeholder="Specific takeaway or hook angle"
                      className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs outline-none focus:border-[var(--accent)]"
                    />
                  </div>
                  <div className="col-span-1 flex justify-end pt-5">
                    <button
                      type="button"
                      aria-label={`Remove day ${item.day}`}
                      onClick={() => setItems((prev) => prev.filter((_, rIdx) => rIdx !== idx))}
                      className="rounded-lg p-1 text-[var(--text-muted)] hover:text-[var(--danger)]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="flex items-center justify-between border-t border-[var(--border)] px-5 py-3.5">
            <button
              type="button"
              onClick={handleAddDay}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border)] px-3 py-1.5 text-xs font-medium text-[var(--text)] hover:bg-[var(--surface-hover)]"
            >
              <Plus className="h-3.5 w-3.5" />
              Add day
            </button>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-xl border border-[var(--border)] px-4 py-1.5 text-xs text-[var(--text-muted)] hover:bg-[var(--surface-hover)]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSaving}
                className="rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-4 py-1.5 text-xs font-medium text-[var(--accent-foreground)] hover:bg-[var(--accent-hover)] disabled:opacity-50"
              >
                {isSaving ? "Saving..." : "Save outline"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}

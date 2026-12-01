"use client";

import { AlertTriangle, Send, X } from "lucide-react";

import { imagesApi } from "@/lib/api";
import type { ImageItem } from "@/lib/types";

interface PublishConfirmDialogProps {
  open: boolean;
  dryRun: boolean;
  finalText: string;
  images?: ImageItem[];
  isSubmitting: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export function PublishConfirmDialog({
  open,
  dryRun,
  finalText,
  images = [],
  isSubmitting,
  onCancel,
  onConfirm,
}: PublishConfirmDialogProps) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs"
      onClick={onCancel}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="publish-confirm-title"
        className="w-full max-w-lg rounded-2xl border border-[var(--gold-border)] bg-[var(--surface)] p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-5 w-5 text-[var(--gold)]" />
            <h3 id="publish-confirm-title" className="text-base font-semibold">
              Confirm LinkedIn Publish
            </h3>
          </div>
          <button
            type="button"
            onClick={onCancel}
            aria-label="Close confirmation"
            className="rounded-lg p-1 text-[var(--text-muted)] hover:bg-[var(--surface-hover)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {dryRun ? (
          <div className="mb-3 rounded-xl border border-[var(--gold-border)] bg-[var(--gold-soft)] px-3.5 py-2.5 text-xs text-[var(--gold)]">
            <strong>DRY RUN is enabled:</strong> This will simulate publishing and return a mock
            URN without posting publicly to LinkedIn.
          </div>
        ) : (
          <div className="mb-3 rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-[var(--danger)]">
            This will publish publicly to your LinkedIn profile now.
          </div>
        )}

        <pre className="max-h-64 overflow-y-auto whitespace-pre-wrap rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3.5 font-sans text-xs leading-relaxed">
          {finalText}
        </pre>

        {images.length > 0 && (
          <div className="mt-3 space-y-1.5">
            <div className="text-[11px] font-medium text-[var(--text-muted)]">
              Attached images ({images.length} ·{" "}
              {images.length === 1 ? "single image post" : "multi-image post"})
            </div>
            <div className="flex flex-wrap gap-2">
              {images.map((img) => (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  key={img.id}
                  src={imagesApi.fileUrl(img.id)}
                  alt={img.alt_text || img.filename}
                  className="h-14 w-14 rounded-lg border border-[var(--border)] object-cover"
                />
              ))}
            </div>
          </div>
        )}

        <div className="mt-2 text-right text-[11px] text-[var(--text-muted)]">
          {finalText.length} / 3,000 characters
        </div>

        <div className="mt-5 flex justify-end gap-2">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-xl border border-[var(--border)] px-4 py-2 text-xs text-[var(--text-muted)] hover:bg-[var(--surface-hover)]"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={isSubmitting || finalText.length > 3000}
            onClick={onConfirm}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-4 py-2 text-xs font-medium text-[var(--accent-foreground)] transition hover:bg-[var(--accent-hover)] disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            {isSubmitting ? "Publishing..." : dryRun ? "Confirm Dry Run" : "Confirm Publish"}
          </button>
        </div>
      </div>
    </div>
  );
}

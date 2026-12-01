"use client";

import { ExternalLink } from "lucide-react";

import type { PostSource } from "@/lib/types";

interface SourcesPanelProps {
  sources: PostSource[];
}

export function SourcesPanel({ sources }: SourcesPanelProps) {
  if (!sources || sources.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-[var(--border)] p-5 text-center text-xs text-[var(--text-muted)]">
        No web research sources attached to this post.
      </div>
    );
  }

  return (
    <div className="space-y-2.5">
      {sources.map((src) => (
        <a
          key={`${src.id}-${src.url}`}
          href={src.url}
          target="_blank"
          rel="noopener noreferrer"
          className="block rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3.5 transition hover:border-[var(--gold-border)]"
        >
          <div className="flex items-start justify-between gap-2">
            <div className="text-xs font-semibold text-[var(--text)]">
              <span className="mr-1.5 rounded bg-[var(--gold-soft)] px-1.5 py-0.5 text-[var(--gold)]">
                [{src.id}]
              </span>
              {src.title}
            </div>
            <ExternalLink className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
          </div>
          {src.snippet && (
            <p className="mt-1.5 line-clamp-3 text-xs leading-relaxed text-[var(--text-muted)]">
              {src.snippet}
            </p>
          )}
          <div className="mt-1.5 truncate text-[11px] text-[var(--accent)]">{src.url}</div>
        </a>
      ))}
    </div>
  );
}

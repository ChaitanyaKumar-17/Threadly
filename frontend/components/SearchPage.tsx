"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FileText, MessageSquare, Search, X } from "lucide-react";

import { searchApi } from "@/lib/api";

interface SearchPageProps {
  open: boolean;
  onClose: () => void;
  onSelectThread: (threadId: number) => void;
}

export function SearchPage({ open, onClose, onSelectThread }: SearchPageProps) {
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");

  useEffect(() => {
    const t = setTimeout(() => setDebounced(query.trim()), 200);
    return () => clearTimeout(t);
  }, [query]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const { data: results = [], isFetching } = useQuery({
    queryKey: ["global-search", debounced],
    queryFn: () => searchApi.query(debounced),
    enabled: open && debounced.length > 0,
  });

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/65 p-4 pt-16 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Global search"
        className="flex max-h-[78vh] w-full max-w-2xl flex-col rounded-2xl border border-[var(--gold-border)] bg-[var(--surface)] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 border-b border-[var(--border)] px-4 py-3">
          <Search className="h-4 w-4 text-[var(--gold)]" />
          <input
            autoFocus
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search posts and messages across all threads (display only)..."
            className="flex-1 bg-transparent text-sm outline-none"
          />
          <button
            type="button"
            onClick={onClose}
            aria-label="Close search"
            className="rounded-lg p-1 text-[var(--text-muted)] hover:bg-[var(--surface-hover)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {!debounced ? (
            <div className="py-10 text-center text-xs text-[var(--text-muted)]">
              Type keywords to search across all threads. Results here are strictly for display
              and never shared across thread prompts.
            </div>
          ) : isFetching ? (
            <div className="py-10 text-center text-xs text-[var(--text-muted)]">
              Searching...
            </div>
          ) : results.length === 0 ? (
            <div className="py-10 text-center text-xs text-[var(--text-muted)]">
              No matches found for &ldquo;{debounced}&rdquo;.
            </div>
          ) : (
            <div className="space-y-2">
              {results.map((item, idx) => (
                <button
                  key={`${item.thread_id}-${item.kind}-${item.ref_id}-${idx}`}
                  type="button"
                  onClick={() => {
                    onSelectThread(item.thread_id);
                    onClose();
                  }}
                  className="block w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3.5 text-left transition hover:border-[var(--gold-border)]"
                >
                  <div className="mb-1 flex items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-[var(--text)]">
                      {item.thread_title}
                    </span>
                    <span className="inline-flex items-center gap-1 rounded bg-[var(--surface)] px-2 py-0.5 text-[10px] text-[var(--gold)]">
                      {item.kind === "post" ? (
                        <FileText className="h-3 w-3" />
                      ) : (
                        <MessageSquare className="h-3 w-3" />
                      )}
                      {item.kind}
                    </span>
                  </div>
                  <p className="line-clamp-2 text-xs text-[var(--text-muted)]">
                    {item.snippet}
                  </p>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

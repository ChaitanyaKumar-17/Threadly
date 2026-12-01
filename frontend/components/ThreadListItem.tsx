"use client";

import { useEffect, useState } from "react";
import {
  Archive,
  ArchiveRestore,
  Download,
  GitFork,
  MoreHorizontal,
  Pencil,
  Pin,
  PinOff,
  Trash2,
} from "lucide-react";

import { exportApi } from "@/lib/api";
import type { Thread } from "@/lib/types";
import { cn } from "@/lib/utils";

interface ThreadListItemProps {
  thread: Thread;
  active: boolean;
  onSelect: (id: number) => void;
  onRename: (id: number, title: string) => Promise<void>;
  onTogglePin: (thread: Thread) => Promise<void>;
  onToggleArchive: (thread: Thread) => Promise<void>;
  onFork: (thread: Thread) => Promise<void>;
  onDelete: (thread: Thread) => void;
}

export function ThreadListItem({
  thread,
  active,
  onSelect,
  onRename,
  onTogglePin,
  onToggleArchive,
  onFork,
  onDelete,
}: ThreadListItemProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draftTitle, setDraftTitle] = useState(thread.title);

  useEffect(() => {
    setDraftTitle(thread.title);
  }, [thread.title]);

  const commitRename = async () => {
    const trimmed = draftTitle.trim();
    setEditing(false);
    if (trimmed && trimmed !== thread.title) {
      await onRename(thread.id, trimmed);
    } else {
      setDraftTitle(thread.title);
    }
  };

  return (
    <div
      className={cn(
        "group relative flex items-center justify-between gap-2 rounded-xl px-2.5 py-2 text-sm transition",
        active
          ? "bg-[var(--surface)] text-[var(--text)] ring-1 ring-[var(--gold-border)]"
          : "text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
      )}
    >
      <button
        type="button"
        onClick={() => onSelect(thread.id)}
        className="flex min-w-0 flex-1 flex-col items-start gap-1 text-left"
      >
        <div className="flex w-full items-center gap-1.5">
          {thread.pinned && <Pin className="h-3 w-3 shrink-0 text-[var(--gold)]" />}
          {editing ? (
            <input
              autoFocus
              value={draftTitle}
              onClick={(e) => e.stopPropagation()}
              onChange={(e) => setDraftTitle(e.target.value)}
              onBlur={commitRename}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  void commitRename();
                } else if (e.key === "Escape") {
                  setEditing(false);
                  setDraftTitle(thread.title);
                }
              }}
              className="w-full rounded border border-[var(--accent)] bg-[var(--bg)] px-1.5 py-0.5 text-xs text-[var(--text)] outline-none"
            />
          ) : (
            <span className="truncate font-medium text-[var(--text)]">{thread.title}</span>
          )}
          {thread.has_pending_review && (
            <span
              title="Draft awaiting review"
              className="ml-auto h-2 w-2 shrink-0 rounded-full bg-[var(--gold)]"
            />
          )}
        </div>

        <div className="flex items-center gap-1.5 text-[11px] text-[var(--text-muted)]">
          <span
            className={cn(
              "rounded-md px-1.5 py-0.5 font-medium",
              thread.mode === "series"
                ? "border border-[var(--gold-border)] bg-[var(--gold-soft)] text-[var(--gold)]"
                : "bg-[var(--accent-soft)] text-[var(--accent)]"
            )}
          >
            {thread.mode === "series"
              ? `Series ${thread.current_day ?? 0}/${thread.series_total_days ?? 100}`
              : "Quick"}
          </span>
        </div>
      </button>

      <div className="relative shrink-0">
        <button
          type="button"
          aria-label={`Thread actions for ${thread.title}`}
          onClick={(e) => {
            e.stopPropagation();
            setMenuOpen((prev) => !prev);
          }}
          className={cn(
            "rounded-lg p-1 text-[var(--text-muted)] transition hover:bg-[var(--bg)] hover:text-[var(--text)]",
            menuOpen ? "opacity-100" : "opacity-0 group-hover:opacity-100 focus:opacity-100"
          )}
        >
          <MoreHorizontal className="h-4 w-4" />
        </button>

        {menuOpen && (
          <>
            <div
              className="fixed inset-0 z-20"
              onClick={() => setMenuOpen(false)}
            />
            <div className="absolute right-0 top-7 z-30 w-40 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-1 shadow-xl">
              <button
                type="button"
                onClick={() => {
                  setMenuOpen(false);
                  setEditing(true);
                }}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[var(--text)] hover:bg-[var(--surface-hover)]"
              >
                <Pencil className="h-3.5 w-3.5" />
                Rename
              </button>
              <button
                type="button"
                onClick={() => {
                  setMenuOpen(false);
                  void onTogglePin(thread);
                }}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[var(--text)] hover:bg-[var(--surface-hover)]"
              >
                {thread.pinned ? (
                  <>
                    <PinOff className="h-3.5 w-3.5" />
                    Unpin
                  </>
                ) : (
                  <>
                    <Pin className="h-3.5 w-3.5" />
                    Pin
                  </>
                )}
              </button>
              <button
                type="button"
                onClick={() => {
                  setMenuOpen(false);
                  void onFork(thread);
                }}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[var(--text)] hover:bg-[var(--surface-hover)]"
              >
                <GitFork className="h-3.5 w-3.5" />
                Fork thread
              </button>
              <a
                href={exportApi.threadUrl(thread.id, "md")}
                onClick={() => setMenuOpen(false)}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[var(--text)] hover:bg-[var(--surface-hover)]"
              >
                <Download className="h-3.5 w-3.5" />
                Export MD
              </a>
              <a
                href={exportApi.threadUrl(thread.id, "json")}
                onClick={() => setMenuOpen(false)}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[var(--text)] hover:bg-[var(--surface-hover)]"
              >
                <Download className="h-3.5 w-3.5" />
                Export JSON
              </a>
              <button
                type="button"
                onClick={() => {
                  setMenuOpen(false);
                  void onToggleArchive(thread);
                }}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[var(--text)] hover:bg-[var(--surface-hover)]"
              >
                {thread.archived ? (
                  <>
                    <ArchiveRestore className="h-3.5 w-3.5" />
                    Unarchive
                  </>
                ) : (
                  <>
                    <Archive className="h-3.5 w-3.5" />
                    Archive
                  </>
                )}
              </button>
              <div className="my-1 border-t border-[var(--border)]" />
              <button
                type="button"
                onClick={() => {
                  setMenuOpen(false);
                  onDelete(thread);
                }}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[var(--danger)] hover:bg-red-500/10"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

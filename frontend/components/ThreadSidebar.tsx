"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Archive,
  Command,
  Globe,
  Moon,
  PanelLeftClose,
  Plus,
  Search,
  Settings,
  Sun,
  X,
} from "lucide-react";

import { ThreadListItem } from "@/components/ThreadListItem";
import { useTheme } from "@/components/providers";
import type { AppSettings, LinkedInStatus, Thread } from "@/lib/types";
import { cn } from "@/lib/utils";

interface ThreadSidebarProps {
  threads: Thread[];
  activeThreadId: number | null;
  searchQuery: string;
  showArchived: boolean;
  isLoading: boolean;
  settings?: AppSettings;
  linkedinStatus?: LinkedInStatus;
  mobileOpen: boolean;
  desktopCollapsed?: boolean;
  onCloseMobile: () => void;
  onToggleDesktopCollapse?: () => void;
  onSearchChange: (q: string) => void;
  onToggleArchived: () => void;
  onOpenNewThread: () => void;
  onOpenGlobalSearch: () => void;
  onOpenSettings: () => void;
  onSelectThread: (id: number) => void;
  onRenameThread: (id: number, title: string) => Promise<void>;
  onTogglePin: (thread: Thread) => Promise<void>;
  onToggleArchive: (thread: Thread) => Promise<void>;
  onForkThread: (thread: Thread) => Promise<void>;
  onRequestDelete: (thread: Thread) => void;
}

interface GroupedThreads {
  label: string;
  items: Thread[];
}

function groupThreads(threads: Thread[]): GroupedThreads[] {
  const pinned: Thread[] = [];
  const today: Thread[] = [];
  const last7Days: Thread[] = [];
  const older: Thread[] = [];

  const now = Date.now();
  const oneDayMs = 24 * 60 * 60 * 1000;

  for (const thread of threads) {
    if (thread.pinned) {
      pinned.push(thread);
      continue;
    }
    const updatedMs = new Date(thread.updated_at).getTime();
    const ageMs = Number.isNaN(updatedMs) ? 0 : now - updatedMs;
    if (ageMs < oneDayMs) {
      today.push(thread);
    } else if (ageMs < 7 * oneDayMs) {
      last7Days.push(thread);
    } else {
      older.push(thread);
    }
  }

  return [
    { label: "Pinned", items: pinned },
    { label: "Today", items: today },
    { label: "Previous 7 days", items: last7Days },
    { label: "Older", items: older },
  ].filter((g) => g.items.length > 0);
}

export function ThreadSidebar({
  threads,
  activeThreadId,
  searchQuery,
  showArchived,
  isLoading,
  settings,
  linkedinStatus,
  mobileOpen,
  desktopCollapsed = false,
  onCloseMobile,
  onToggleDesktopCollapse,
  onSearchChange,
  onToggleArchived,
  onOpenNewThread,
  onOpenGlobalSearch,
  onOpenSettings,
  onSelectThread,
  onRenameThread,
  onTogglePin,
  onToggleArchive,
  onForkThread,
  onRequestDelete,
}: ThreadSidebarProps) {
  const { theme, toggleTheme } = useTheme();
  const [isMac, setIsMac] = useState(false);

  useEffect(() => {
    setIsMac(/Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent));
  }, []);

  const groups = useMemo(() => groupThreads(threads), [threads]);

  const sidebarBody = (
    <div className="flex h-full w-72 flex-col border-r border-[var(--border)] bg-[var(--bg-sidebar)]">
      <div className="flex items-center justify-between px-4 py-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg border border-[var(--gold-border)] bg-gradient-to-br from-[#0d1610] to-[var(--accent)] text-xs font-bold text-[var(--gold)] shadow-xs">
            T
          </div>
          <span className="text-base font-semibold tracking-tight">Threadly</span>
        </div>
        <div className="flex items-center gap-1">
          {onToggleDesktopCollapse && (
            <button
              type="button"
              onClick={onToggleDesktopCollapse}
              aria-label="Collapse sidebar"
              title="Collapse sidebar"
              className="hidden rounded-lg p-1.5 text-[var(--text-muted)] transition hover:bg-[var(--surface-hover)] hover:text-[var(--text)] md:inline-flex"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )}
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close sidebar"
            className="rounded-lg p-1 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] md:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="space-y-2.5 px-3 pb-3">
        <button
          type="button"
          onClick={onOpenNewThread}
          className="flex w-full items-center justify-between rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-3.5 py-2.5 text-sm font-medium text-[var(--accent-foreground)] shadow-sm transition hover:bg-[var(--accent-hover)]"
        >
          <span className="flex items-center gap-2">
            <Plus className="h-4 w-4 text-[#f5d77f]" />
            New thread
          </span>
          <kbd className="inline-flex items-center gap-0.5 rounded-md border border-[#d4af37]/35 bg-black/30 px-1.5 py-1 font-sans text-[10px] font-medium leading-none text-[#f5d77f]">
            {isMac ? (
              <>
                <Command className="h-2.5 w-2.5" />
                <span>K</span>
              </>
            ) : (
              <span>Ctrl+K</span>
            )}
          </kbd>
        </button>

        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-[var(--text-muted)]" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search threads..."
            className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] py-2 pl-8 pr-3 text-xs outline-none focus:border-[var(--accent)]"
          />
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={onToggleArchived}
            className={cn(
              "flex flex-1 items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs transition",
              showArchived
                ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                : "text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
            )}
          >
            <Archive className="h-3.5 w-3.5" />
            {showArchived ? "Viewing archived" : "Archived"}
          </button>
          <button
            type="button"
            onClick={onOpenGlobalSearch}
            className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs text-[var(--text-muted)] transition hover:bg-[var(--surface-hover)] hover:text-[var(--gold)]"
            title="Global search across all threads"
          >
            <Globe className="h-3.5 w-3.5" />
            All
          </button>
        </div>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto px-3 py-1">
        {isLoading ? (
          <div className="space-y-2">
            {[1, 2, 3].map((n) => (
              <div
                key={n}
                className="h-12 animate-pulse rounded-xl bg-[var(--surface)]"
              />
            ))}
          </div>
        ) : groups.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[var(--border)] p-4 text-center text-xs text-[var(--text-muted)]">
            {showArchived
              ? "No archived threads."
              : searchQuery
                ? "No matching threads."
                : "No threads yet. Create one to get started."}
          </div>
        ) : (
          groups.map((group) => (
            <div key={group.label} className="space-y-1">
              <div className="px-2 text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                {group.label}
              </div>
              {group.items.map((thread) => (
                <ThreadListItem
                  key={thread.id}
                  thread={thread}
                  active={thread.id === activeThreadId}
                  onSelect={(id) => {
                    onSelectThread(id);
                    onCloseMobile();
                  }}
                  onRename={onRenameThread}
                  onTogglePin={onTogglePin}
                  onToggleArchive={onToggleArchive}
                  onFork={onForkThread}
                  onDelete={onRequestDelete}
                />
              ))}
            </div>
          ))
        )}
      </div>

      <div className="border-t border-[var(--border)] p-3">
        <button
          type="button"
          onClick={onOpenSettings}
          className="mb-2 flex w-full items-center justify-between rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-left text-xs transition hover:border-[var(--gold-border)]"
        >
          <div className="flex min-w-0 items-center gap-2">
            <span
              className={cn(
                "h-2 w-2 shrink-0 rounded-full",
                linkedinStatus?.connected
                  ? linkedinStatus.expiring_soon
                    ? "bg-[var(--gold)]"
                    : "bg-[var(--success)]"
                  : "bg-[var(--danger)]"
              )}
            />
            <span className="truncate font-medium">
              {linkedinStatus?.connected
                ? linkedinStatus.name || "LinkedIn connected"
                : "LinkedIn disconnected"}
            </span>
          </div>
          {settings?.dry_run !== false && (
            <span className="shrink-0 rounded border border-[var(--gold-border)] bg-[var(--gold-soft)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--gold)]">
              DRY RUN
            </span>
          )}
        </button>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onOpenSettings}
            className="flex flex-1 items-center gap-2 rounded-xl px-3 py-2 text-xs text-[var(--text-muted)] transition hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
          >
            <Settings className="h-4 w-4" />
            Settings
          </button>
          <button
            type="button"
            onClick={toggleTheme}
            aria-label="Toggle color theme"
            title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            className="flex items-center gap-1.5 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-muted)] transition hover:border-[var(--gold-border)] hover:text-[var(--gold)]"
          >
            {theme === "dark" ? (
              <>
                <Sun className="h-3.5 w-3.5 text-[var(--gold)]" />
                <span>Light</span>
              </>
            ) : (
              <>
                <Moon className="h-3.5 w-3.5 text-[var(--accent)]" />
                <span>Dark</span>
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside
        className={cn(
          "hidden h-full shrink-0 transition-[width] duration-200 md:block",
          desktopCollapsed ? "md:w-0 md:overflow-hidden" : "md:w-72"
        )}
      >
        {sidebarBody}
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div className="fixed inset-0 bg-black/60" onClick={onCloseMobile} />
          <div className="relative z-10 h-full">{sidebarBody}</div>
        </div>
      )}
    </>
  );
}

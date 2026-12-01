"use client";

import { useMemo, useState } from "react";
import { ChevronDown, ChevronUp, Flame, ListOrdered, Play } from "lucide-react";

import { HeatmapCalendar } from "@/components/HeatmapCalendar";
import { ProgressRing } from "@/components/ProgressRing";
import type { OutlineItem, PostItem, Thread } from "@/lib/types";

interface SeriesBarProps {
  thread: Thread;
  posts: PostItem[];
  disabled: boolean;
  onNextDay: () => void;
  onOpenOutline: () => void;
}

export function parseSeriesOutline(rawJson: string | null): OutlineItem[] {
  if (!rawJson) return [];
  try {
    const parsed = JSON.parse(rawJson) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter((x): x is Record<string, unknown> => Boolean(x && typeof x === "object"))
      .map((x, idx) => ({
        day: typeof x.day === "number" ? x.day : idx + 1,
        topic: String(x.topic ?? ""),
        angle: String(x.angle ?? ""),
      }))
      .filter((x) => x.topic.length > 0);
  } catch {
    return [];
  }
}

export function SeriesBar({
  thread,
  posts,
  disabled,
  onNextDay,
  onOpenOutline,
}: SeriesBarProps) {
  const [collapsed, setCollapsed] = useState(false);

  const outline = useMemo(
    () => parseSeriesOutline(thread.series_outline_json),
    [thread.series_outline_json]
  );

  if (thread.mode !== "series") return null;

  const totalDays = thread.series_total_days ?? 100;
  const completedDays = posts.filter(
    (p) => p.day_number && (p.status === "approved" || p.status === "published")
  );
  const completedCount = completedDays.length;

  const completedDaySet = new Set(completedDays.map((p) => p.day_number as number));
  let streak = 0;
  const maxCompletedDay = Math.max(0, ...completedDaySet);
  for (let d = maxCompletedDay; d >= 1; d--) {
    if (completedDaySet.has(d)) streak++;
    else break;
  }

  const nextDayNum =
    Math.max(
      0,
      ...posts
        .filter((p) => p.day_number && p.status !== "rejected")
        .map((p) => p.day_number as number)
    ) + 1;

  const upcoming = outline.filter((item) => item.day >= nextDayNum).slice(0, 3);

  return (
    <div className="border-b border-[var(--border)] bg-[var(--surface)]/70 px-4 py-2.5 md:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <ProgressRing completed={completedCount} total={totalDays} />
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
              <span>
                {completedCount}/{totalDays} days completed
              </span>
              <span className="inline-flex items-center gap-1 rounded-full border border-[var(--gold-border)] bg-[var(--gold-soft)] px-2 py-0.5 text-[10px] text-[var(--gold)]">
                <Flame className="h-3 w-3" />
                {streak} day streak
              </span>
            </div>
            <p className="text-[11px] text-[var(--text-muted)]">
              {thread.series_niche || thread.title}
              {thread.series_audience ? ` · ${thread.series_audience}` : ""}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onOpenOutline}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-xs font-medium text-[var(--text)] transition hover:border-[var(--gold-border)] hover:text-[var(--gold)]"
          >
            <ListOrdered className="h-3.5 w-3.5" />
            Outline ({outline.length})
          </button>
          <button
            type="button"
            disabled={disabled}
            onClick={onNextDay}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-3.5 py-1.5 text-xs font-medium text-[var(--accent-foreground)] transition hover:bg-[var(--accent-hover)] disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5 text-[var(--gold)]" />
            Next day (Day {nextDayNum})
          </button>
          <button
            type="button"
            onClick={() => setCollapsed((prev) => !prev)}
            aria-label={collapsed ? "Expand series bar" : "Collapse series bar"}
            className="rounded-lg p-1.5 text-[var(--text-muted)] hover:bg-[var(--surface-hover)]"
          >
            {collapsed ? (
              <ChevronDown className="h-4 w-4" />
            ) : (
              <ChevronUp className="h-4 w-4" />
            )}
          </button>
        </div>
      </div>

      {!collapsed && (
        <div className="mt-3 space-y-2 border-t border-[var(--border)] pt-2.5">
          <HeatmapCalendar totalDays={totalDays} posts={posts} outline={outline} />
          {upcoming.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-[var(--text-muted)]">
              <span className="font-medium text-[var(--gold)]">Up next:</span>
              {upcoming.map((item) => (
                <span
                  key={item.day}
                  className="rounded-md border border-[var(--border)] bg-[var(--bg)] px-2 py-0.5"
                >
                  Day {item.day}: {item.topic}
                </span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

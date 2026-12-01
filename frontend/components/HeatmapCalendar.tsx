"use client";

import type { OutlineItem, PostItem } from "@/lib/types";
import { cn } from "@/lib/utils";

interface HeatmapCalendarProps {
  totalDays: number;
  posts: PostItem[];
  outline: OutlineItem[];
}

export function HeatmapCalendar({ totalDays, posts, outline }: HeatmapCalendarProps) {
  const displayDays = Math.min(Math.max(1, totalDays), 100);
  const postByDay = new Map<number, PostItem>();
  for (const post of posts) {
    if (post.day_number && post.status !== "rejected") {
      postByDay.set(post.day_number, post);
    }
  }
  const outlineByDay = new Map<number, OutlineItem>();
  for (const item of outline) {
    outlineByDay.set(item.day, item);
  }

  return (
    <div className="flex flex-wrap gap-1" aria-label="Series day progress heatmap">
      {Array.from({ length: displayDays }, (_, idx) => {
        const day = idx + 1;
        const post = postByDay.get(day);
        const planned = outlineByDay.get(day);
        const status = post?.status ?? "planned";
        const label = `Day ${day}${planned?.topic ? `: ${planned.topic}` : post?.topic ? `: ${post.topic}` : ""} (${status})`;

        return (
          <span
            key={day}
            title={label}
            className={cn(
              "h-2.5 w-2.5 rounded-[3px] border transition",
              status === "published"
                ? "border-[var(--accent)] bg-[var(--accent)]"
                : status === "approved"
                  ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                  : status === "in_review" || status === "drafting"
                    ? "border-[var(--gold)] bg-[var(--gold)]"
                    : "border-[var(--border)] bg-[var(--bg)]"
            )}
          />
        );
      })}
    </div>
  );
}

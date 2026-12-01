"use client";

import { useState } from "react";
import { Globe, Loader2, MessageSquare, Repeat2, Send, ThumbsUp } from "lucide-react";

import { imagesApi } from "@/lib/api";
import type { ImageItem } from "@/lib/types";
import { cn } from "@/lib/utils";

interface LinkedInPreviewProps {
  text: string;
  images?: ImageItem[];
  authorName?: string;
  isLoading?: boolean;
  loadingLabel?: string;
}

const FOLD_CHAR_LIMIT = 210;

export function LinkedInPreview({
  text,
  images = [],
  authorName = "Your LinkedIn Profile",
  isLoading = false,
  loadingLabel = "Updating post...",
}: LinkedInPreviewProps) {
  const [expanded, setExpanded] = useState(false);

  const lines = text.split("\n");
  const needsTruncation = text.length > FOLD_CHAR_LIMIT || lines.length > 3;
  const truncatedText = needsTruncation
    ? lines.slice(0, 3).join("\n").slice(0, FOLD_CHAR_LIMIT).trimEnd()
    : text;

  const initials =
    authorName
      .split(" ")
      .filter(Boolean)
      .slice(0, 2)
      .map((w) => w[0]?.toUpperCase() ?? "")
      .join("") || "YN";

  const visibleImages = images.slice(0, 4);
  const extraCount = Math.max(0, images.length - 4);

  return (
    <div className="relative rounded-2xl border border-[var(--border)] bg-[var(--bg)] p-4">
      <div className={cn("transition", isLoading && "pointer-events-none select-none opacity-45")}>
      <div className="mb-3 flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-full border border-[var(--gold-border)] bg-[var(--accent-soft)] text-xs font-bold text-[var(--gold)]">
          {initials}
        </div>
        <div className="min-w-0">
          <div className="truncate text-sm font-semibold">{authorName}</div>
          <div className="flex items-center gap-1 text-[11px] text-[var(--text-muted)]">
            <span>Just now</span>
            <span>·</span>
            <Globe className="h-3 w-3" />
          </div>
        </div>
      </div>

      <div className="whitespace-pre-wrap text-sm leading-relaxed text-[var(--text)]">
        {expanded || !needsTruncation ? (
          text || <span className="text-[var(--text-muted)]">No draft text yet.</span>
        ) : (
          <>
            {truncatedText}
            <button
              type="button"
              onClick={() => setExpanded(true)}
              className="ml-1 font-medium text-[var(--text-muted)] hover:text-[var(--text)]"
            >
              ...see more
            </button>
          </>
        )}
      </div>

      {expanded && needsTruncation && (
        <button
          type="button"
          onClick={() => setExpanded(false)}
          className="mt-2 text-xs text-[var(--text-muted)] hover:text-[var(--text)]"
        >
          Show fold preview
        </button>
      )}

      {visibleImages.length > 0 && (
        <div
          className={cn(
            "mt-3 grid gap-1.5 overflow-hidden rounded-xl border border-[var(--border)]",
            visibleImages.length === 1 ? "grid-cols-1" : "grid-cols-2"
          )}
        >
          {visibleImages.map((img, idx) => {
            const isOverflowTile = idx === 3 && extraCount > 0;
            return (
              <div key={img.id} className="relative bg-[var(--surface)]">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={imagesApi.fileUrl(img.id)}
                  alt={img.alt_text || img.filename}
                  className={cn(
                    "w-full object-cover",
                    visibleImages.length === 1 ? "max-h-72" : "h-40"
                  )}
                />
                {isOverflowTile && (
                  <div className="absolute inset-0 flex items-center justify-center bg-black/60 text-lg font-bold text-white">
                    +{extraCount}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      <div className="mt-4 flex items-center justify-between border-t border-[var(--border)] pt-2.5 text-xs text-[var(--text-muted)]">
        <span className="inline-flex items-center gap-1">
          <ThumbsUp className="h-3.5 w-3.5" /> Like
        </span>
        <span className="inline-flex items-center gap-1">
          <MessageSquare className="h-3.5 w-3.5" /> Comment
        </span>
        <span className="inline-flex items-center gap-1">
          <Repeat2 className="h-3.5 w-3.5" /> Repost
        </span>
        <span className="inline-flex items-center gap-1">
          <Send className="h-3.5 w-3.5" /> Send
        </span>
      </div>
      </div>

      {isLoading && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 rounded-2xl bg-[var(--bg)]/45">
          <Loader2 className="h-7 w-7 animate-spin text-[var(--gold)]" />
          <span className="rounded-full border border-[var(--gold-border)] bg-[var(--surface)] px-3 py-1 text-xs font-medium text-[var(--gold)] shadow-sm">
            {loadingLabel}
          </span>
        </div>
      )}
    </div>
  );
}

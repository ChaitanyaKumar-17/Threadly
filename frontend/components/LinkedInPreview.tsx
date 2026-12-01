"use client";

import { useState } from "react";
import { Globe, MessageSquare, Repeat2, Send, ThumbsUp } from "lucide-react";

interface LinkedInPreviewProps {
  text: string;
  authorName?: string;
}

const FOLD_CHAR_LIMIT = 210;

export function LinkedInPreview({
  text,
  authorName = "Your LinkedIn Profile",
}: LinkedInPreviewProps) {
  const [expanded, setExpanded] = useState(false);

  const lines = text.split("\n");
  const needsTruncation = text.length > FOLD_CHAR_LIMIT || lines.length > 3;
  const truncatedText = needsTruncation
    ? lines.slice(0, 3).join("\n").slice(0, FOLD_CHAR_LIMIT).trimEnd()
    : text;

  const initials = authorName
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("") || "YN";

  return (
    <div className="rounded-2xl border border-[var(--border)] bg-[var(--bg)] p-4">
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
  );
}

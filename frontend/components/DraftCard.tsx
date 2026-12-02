"use client";

import { Eye, FileText, ImageIcon, Link2, Sparkles } from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import type { PostItem } from "@/lib/types";

interface DraftCardProps {
  postId: number | null;
  version: number;
  preview: string;
  post?: PostItem | null;
  isActiveReview: boolean;
  onOpenReview: (postId: number | null) => void;
}

export function DraftCard({
  postId,
  version,
  preview,
  post,
  isActiveReview,
  onOpenReview,
}: DraftCardProps) {
  const isDryRunPlaceholder = Boolean(post?.linkedin_urn?.startsWith("urn:li:share:dryrun-"));
  const displayStatus = isDryRunPlaceholder
    ? "approved"
    : post?.status ?? (isActiveReview ? "in_review" : "drafting");
  const sourcesCount = post?.sources?.length ?? 0;
  const imagesCount = post?.images?.length ?? 0;
  const displayText = post?.drafts?.find((d) => d.version === version)?.text || preview;

  return (
    <div className="w-full rounded-2xl border border-[var(--gold-border)] bg-[var(--surface)] p-4 shadow-sm">
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="flex h-6 w-6 items-center justify-center rounded-lg bg-[var(--gold-soft)] text-[var(--gold)]">
            <Sparkles className="h-3.5 w-3.5" />
          </div>
          <span className="text-xs font-semibold text-[var(--gold)]">
            LinkedIn Draft · v{version}
          </span>
          <StatusBadge status={displayStatus} />
        </div>

        <button
          type="button"
          onClick={() => onOpenReview(postId)}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-[var(--accent-foreground)] transition hover:bg-[var(--accent-hover)]"
        >
          <Eye className="h-3.5 w-3.5" />
          Review
        </button>
      </div>

      <p className="line-clamp-4 whitespace-pre-wrap rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3 text-xs leading-relaxed text-[var(--text)]">
        {displayText}
      </p>

      <div className="mt-2.5 flex flex-wrap items-center gap-4 text-[11px] text-[var(--text-muted)]">
        <span className="inline-flex items-center gap-1">
          <FileText className="h-3 w-3" />
          {displayText.length} chars
        </span>
        <span className="inline-flex items-center gap-1">
          <Link2 className="h-3 w-3" />
          {sourcesCount} {sourcesCount === 1 ? "source" : "sources"}
        </span>
        <span className="inline-flex items-center gap-1">
          <ImageIcon className="h-3 w-3" />
          {imagesCount} {imagesCount === 1 ? "image" : "images"}
        </span>
        {post?.day_number ? <span>Day {post.day_number}</span> : null}
      </div>
    </div>
  );
}

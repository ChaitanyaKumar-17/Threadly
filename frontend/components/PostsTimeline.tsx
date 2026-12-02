"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ExternalLink, Eye, FileText, Send } from "lucide-react";

import { PublishConfirmDialog } from "@/components/PublishConfirmDialog";
import { StatusBadge } from "@/components/StatusBadge";
import { imagesApi } from "@/lib/api";
import type { PostItem } from "@/lib/types";

interface PostsTimelineProps {
  posts: PostItem[];
  dryRun: boolean;
  isPublishing?: boolean;
  onOpenReview: (postId: number) => void;
  onPublishPost: (postId: number) => Promise<void>;
}

export function PostsTimeline({
  posts,
  dryRun,
  isPublishing = false,
  onOpenReview,
  onPublishPost,
}: PostsTimelineProps) {
  const [publishTarget, setPublishTarget] = useState<PostItem | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const orderedPosts = useMemo(
    () => [...posts].sort((a, b) => a.id - b.id),
    [posts]
  );

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "auto" });
  }, [orderedPosts.length]);

  if (orderedPosts.length === 0) {
    return (
      <div className="flex flex-1 items-center justify-center p-6">
        <div className="max-w-sm rounded-2xl border border-dashed border-[var(--border)] p-8 text-center text-xs text-[var(--text-muted)]">
          <FileText className="mx-auto mb-2 h-6 w-6 text-[var(--gold)]" />
          No posts in this thread yet. Ask Threadly to draft a post in the Chat tab.
        </div>
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto px-4 py-6 md:px-8">
      <div className="mx-auto max-w-3xl space-y-4">
        {orderedPosts.map((post) => {
          const text =
            post.final_text ||
            post.drafts[post.drafts.length - 1]?.text ||
            "";
          const isDryRunPlaceholder = Boolean(
            post.linkedin_urn?.startsWith("urn:li:share:dryrun-")
          );
          const effectiveStatus = isDryRunPlaceholder ? "approved" : post.status;
          const canPublish = effectiveStatus === "approved" && text.trim().length > 0;
          return (
            <div
              key={post.id}
              className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 shadow-xs"
            >
              <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  {post.day_number && (
                    <span className="rounded-md border border-[var(--gold-border)] bg-[var(--gold-soft)] px-2 py-0.5 text-[11px] font-semibold text-[var(--gold)]">
                      Day {post.day_number}
                    </span>
                  )}
                  <h3 className="text-sm font-semibold">
                    {post.topic || "Untitled LinkedIn post"}
                  </h3>
                  <StatusBadge status={effectiveStatus} />
                </div>

                <div className="flex items-center gap-2">
                  {canPublish && (
                    <button
                      type="button"
                      disabled={isPublishing || text.length > 3000}
                      onClick={() => setPublishTarget(post)}
                      className="inline-flex items-center gap-1 rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-[var(--accent-foreground)] transition hover:bg-[var(--accent-hover)] disabled:opacity-40"
                    >
                      <Send className="h-3.5 w-3.5 text-[var(--gold)]" />
                      Publish
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => onOpenReview(post.id)}
                    className="inline-flex items-center gap-1 rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-xs font-medium text-[var(--text)] transition hover:border-[var(--gold-border)] hover:text-[var(--gold)]"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    Inspect
                  </button>
                </div>
              </div>

              {post.summary && (
                <p className="mb-2.5 text-xs text-[var(--text-muted)]">{post.summary}</p>
              )}

              {text && (
                <p className="line-clamp-4 whitespace-pre-wrap rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3 text-xs leading-relaxed">
                  {text}
                </p>
              )}

              {post.images.length > 0 && (
                <div className="mt-2.5 flex flex-wrap gap-2">
                  {post.images.map((img) => (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      key={img.id}
                      src={imagesApi.fileUrl(img.id)}
                      alt={img.alt_text || img.filename}
                      className="h-14 w-14 rounded-lg border border-[var(--border)] object-cover"
                    />
                  ))}
                </div>
              )}

              <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--text-muted)]">
                <span>
                  {post.drafts.length} draft {post.drafts.length === 1 ? "version" : "versions"} ·{" "}
                  {post.sources.length} {post.sources.length === 1 ? "source" : "sources"} ·{" "}
                  {post.images.length} {post.images.length === 1 ? "image" : "images"}
                </span>
                {post.linkedin_url && !isDryRunPlaceholder && (
                  <a
                    href={post.linkedin_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 text-[var(--accent)] hover:underline"
                  >
                    <ExternalLink className="h-3 w-3" />
                    {post.linkedin_urn}
                  </a>
                )}
              </div>
            </div>
          );
        })}
        <div ref={bottomRef} />
      </div>

      <PublishConfirmDialog
        open={Boolean(publishTarget)}
        dryRun={dryRun}
        finalText={
          publishTarget?.final_text ||
          publishTarget?.drafts[publishTarget.drafts.length - 1]?.text ||
          ""
        }
        images={publishTarget?.images ?? []}
        isSubmitting={isPublishing}
        onCancel={() => setPublishTarget(null)}
        onConfirm={async () => {
          if (!publishTarget) return;
          const targetId = publishTarget.id;
          setPublishTarget(null);
          await onPublishPost(targetId);
        }}
      />
    </div>
  );
}

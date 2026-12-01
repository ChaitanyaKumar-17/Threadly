"use client";

import ReactMarkdown from "react-markdown";

import { DraftCard } from "@/components/DraftCard";
import type { ChatMessage, PostItem } from "@/lib/types";
import { cn } from "@/lib/utils";

interface MessageBubbleProps {
  message: ChatMessage;
  postsById: Map<number, PostItem>;
  pendingPostId: number | null;
  onOpenReview: (postId: number | null) => void;
}

export function MessageBubble({
  message,
  postsById,
  pendingPostId,
  onOpenReview,
}: MessageBubbleProps) {
  let meta: Record<string, unknown> | null = null;
  if (message.meta_json) {
    try {
      meta = JSON.parse(message.meta_json) as Record<string, unknown>;
    } catch {
      meta = null;
    }
  }

  if (meta?.type === "draft_card") {
    const postId = typeof meta.post_id === "number" ? meta.post_id : message.post_id;
    const version = typeof meta.version === "number" ? meta.version : 1;
    const preview = typeof meta.preview === "string" ? meta.preview : message.content;
    const post = postId ? postsById.get(postId) ?? null : null;
    const latestDraft = post?.drafts?.length ? post.drafts[post.drafts.length - 1] : null;
    const resolvedVersion = latestDraft?.version ?? version;
    const resolvedPreview = post?.final_text ?? latestDraft?.text ?? preview;

    return (
      <div className="flex justify-start">
        <div className="w-full max-w-[92%]">
          <DraftCard
            postId={postId ?? null}
            version={resolvedVersion}
            preview={resolvedPreview}
            post={post}
            isActiveReview={Boolean(postId && pendingPostId === postId)}
            onOpenReview={onOpenReview}
          />
        </div>
      </div>
    );
  }

  const isUser = message.role === "user";
  return (
    <div className={cn("flex", isUser ? "justify-end" : "justify-start")}>
      <div
        className={cn(
          "max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed",
          isUser
            ? "border border-[var(--gold-border)] bg-[var(--accent)] text-[var(--accent-foreground)]"
            : "border border-[var(--border)] bg-[var(--surface)] text-[var(--text)]"
        )}
      >
        {isUser ? (
          <p className="whitespace-pre-wrap">{message.content}</p>
        ) : (
          <div className="prose prose-sm max-w-none prose-invert:text-[var(--text)] [&>p]:mb-2 [&>p:last-child]:mb-0 [&>ul]:list-disc [&>ul]:pl-5">
            <ReactMarkdown>{message.content}</ReactMarkdown>
          </div>
        )}
      </div>
    </div>
  );
}

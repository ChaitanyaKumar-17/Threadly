"use client";

import { useEffect, useMemo, useRef } from "react";
import ReactMarkdown from "react-markdown";

import { MessageBubble } from "@/components/MessageBubble";
import type { ChatMessage, PostItem, Thread } from "@/lib/types";

interface ChatStreamProps {
  thread: Thread;
  messages: ChatMessage[];
  posts: PostItem[];
  pendingPostId: number | null;
  optimisticUserMsg: string | null;
  streamingReply: string;
  onOpenReview: (postId: number | null) => void;
}

export function ChatStream({
  thread,
  messages,
  posts,
  pendingPostId,
  optimisticUserMsg,
  streamingReply,
  onOpenReview,
}: ChatStreamProps) {
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const postsById = useMemo(() => {
    const map = new Map<number, PostItem>();
    for (const post of posts) {
      map.set(post.id, post);
    }
    return map;
  }, [posts]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, optimisticUserMsg, streamingReply, pendingPostId]);

  return (
    <div className="flex-1 overflow-y-auto px-4 py-6 md:px-8">
      <div className="mx-auto max-w-3xl space-y-4">
        {messages.length === 0 && !optimisticUserMsg && (
          <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 text-sm text-[var(--text-muted)]">
            <p className="font-medium text-[var(--text)]">
              {thread.mode === "series"
                ? `Series ready (${thread.series_niche || thread.title})`
                : "Quick-post thread ready"}
            </p>
            <p className="mt-1 leading-relaxed">
              Ask Threadly to research and draft a LinkedIn post (e.g. &ldquo;Write a post about
              RAG chunking&rdquo;) or brainstorm angles and hooks. Every draft pauses for your
              review before anything can be published.
            </p>
          </div>
        )}

        {messages.map((msg) => (
          <MessageBubble
            key={msg.id}
            message={msg}
            postsById={postsById}
            pendingPostId={pendingPostId}
            onOpenReview={onOpenReview}
          />
        ))}

        {optimisticUserMsg && (
          <div className="flex justify-end">
            <div className="max-w-[85%] rounded-2xl border border-[var(--gold-border)] bg-[var(--accent)] px-4 py-3 text-sm text-[var(--accent-foreground)]">
              <p className="whitespace-pre-wrap">{optimisticUserMsg}</p>
            </div>
          </div>
        )}

        {streamingReply && (
          <div className="flex justify-start">
            <div className="max-w-[85%] rounded-2xl border border-[var(--border)] bg-[var(--surface)] px-4 py-3 text-sm leading-relaxed text-[var(--text)]">
              <ReactMarkdown>{streamingReply}</ReactMarkdown>
            </div>
          </div>
        )}

        <div ref={bottomRef} />
      </div>
    </div>
  );
}

"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  Loader2,
  Menu,
  Moon,
  Pencil,
  Send,
  ShieldCheck,
  Sparkles,
  Sun,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";

import { NewThreadDialog } from "@/components/NewThreadDialog";
import { SettingsDialog } from "@/components/SettingsDialog";
import { ThreadSidebar } from "@/components/ThreadSidebar";
import { useTheme } from "@/components/providers";
import { messagesApi, settingsApi, threadsApi } from "@/lib/api";
import type { ChatMessage, ResumeDecisionInput, Thread, ThreadCreateInput } from "@/lib/types";
import { cn } from "@/lib/utils";

const NODE_LABELS: Record<string, string> = {
  load_context: "Loading thread context",
  route_intent: "Routing intent",
  chat_reply: "Writing reply",
  plan_series: "Planning series",
  plan_topic: "Choosing next topic",
  research: "Researching sources",
  draft: "Drafting LinkedIn post",
  critique: "Checking quality & rules",
  human_review: "Awaiting human review",
  publish: "Publishing post",
  save_memory: "Saving thread memory",
  summarize_if_needed: "Updating thread memory",
};

export function ThreadWorkspace() {
  const queryClient = useQueryClient();
  const { theme, toggleTheme } = useTheme();
  const [selectedThreadId, setSelectedThreadId] = useState<number | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [newDialogOpen, setNewDialogOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Thread | null>(null);
  const [editingHeaderTitle, setEditingHeaderTitle] = useState(false);
  const [headerTitleDraft, setHeaderTitleDraft] = useState("");

  // Phase 2 chat & streaming state
  const [composerText, setComposerText] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [activeNode, setActiveNode] = useState<string | null>(null);
  const [streamingReply, setStreamingReply] = useState("");
  const [optimisticUserMsg, setOptimisticUserMsg] = useState<string | null>(null);
  const chatBottomRef = useRef<HTMLDivElement | null>(null);

  const { data: threads = [], isLoading: threadsLoading } = useQuery({
    queryKey: ["threads", showArchived, searchQuery],
    queryFn: () => threadsApi.list({ archived: showArchived, q: searchQuery }),
  });

  const { data: settings } = useQuery({
    queryKey: ["settings"],
    queryFn: () => settingsApi.get(),
  });

  const activeThread =
    threads.find((t) => t.id === selectedThreadId) ?? threads[0] ?? null;

  const { data: messages = [] } = useQuery({
    queryKey: ["messages", activeThread?.id],
    queryFn: () => messagesApi.list(activeThread!.id),
    enabled: Boolean(activeThread?.id),
  });

  const { data: threadState } = useQuery({
    queryKey: ["thread-state", activeThread?.id],
    queryFn: () => messagesApi.getState(activeThread!.id),
    enabled: Boolean(activeThread?.id),
  });

  useEffect(() => {
    if (activeThread) {
      setHeaderTitleDraft(activeThread.title);
    }
  }, [activeThread?.id, activeThread?.title]);

  useEffect(() => {
    chatBottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, streamingReply, optimisticUserMsg, threadState?.has_pending_interrupt]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setNewDialogOpen(true);
      } else if (e.key === "Escape") {
        setDeleteTarget(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const createMutation = useMutation({
    mutationFn: (payload: ThreadCreateInput) => threadsApi.create(payload),
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: ["threads"] });
      setShowArchived(false);
      setSelectedThreadId(created.id);
      toast.success(`Created "${created.title}"`);
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const updateMutation = useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: number;
      payload: Parameters<typeof threadsApi.update>[1];
    }) => threadsApi.update(id, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["threads"] });
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => threadsApi.remove(id),
    onSuccess: (_data, deletedId) => {
      if (selectedThreadId === deletedId) {
        setSelectedThreadId(null);
      }
      setDeleteTarget(null);
      void queryClient.invalidateQueries({ queryKey: ["threads"] });
      toast.success("Thread deleted");
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const handleRename = async (id: number, title: string) => {
    await updateMutation.mutateAsync({ id, payload: { title } });
    toast.success("Thread renamed");
  };

  const handleTogglePin = async (thread: Thread) => {
    await updateMutation.mutateAsync({
      id: thread.id,
      payload: { pinned: !thread.pinned },
    });
    toast.success(thread.pinned ? "Thread unpinned" : "Thread pinned");
  };

  const handleToggleArchive = async (thread: Thread) => {
    await updateMutation.mutateAsync({
      id: thread.id,
      payload: { archived: !thread.archived },
    });
    toast.success(thread.archived ? "Thread restored" : "Thread archived");
  };

  const commitHeaderRename = async () => {
    setEditingHeaderTitle(false);
    if (!activeThread) return;
    const trimmed = headerTitleDraft.trim();
    if (trimmed && trimmed !== activeThread.title) {
      await handleRename(activeThread.id, trimmed);
    } else {
      setHeaderTitleDraft(activeThread.title);
    }
  };

  const handleSseEvent = (eventName: string, data: Record<string, unknown>) => {
    if (eventName === "node_started" && typeof data.node === "string") {
      setActiveNode(data.node);
    } else if (eventName === "token" && typeof data.text === "string") {
      setStreamingReply((prev) => prev + data.text);
    } else if (eventName === "interrupt") {
      setActiveNode("human_review");
      toast.info("Draft ready for your review");
    } else if (eventName === "open_review") {
      toast.info("Review the draft below and confirm before publishing.");
    } else if (eventName === "error" && typeof data.detail === "string") {
      toast.error(data.detail);
    }
  };

  const refreshThreadQueries = async (threadId: number) => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["messages", threadId] }),
      queryClient.invalidateQueries({ queryKey: ["thread-state", threadId] }),
      queryClient.invalidateQueries({ queryKey: ["threads"] }),
    ]);
  };

  const handleSendMessage = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!activeThread || isStreaming) return;
    const text = composerText.trim();
    if (!text) return;

    setComposerText("");
    setOptimisticUserMsg(text);
    setStreamingReply("");
    setActiveNode("load_context");
    setIsStreaming(true);

    try {
      await messagesApi.streamMessage(activeThread.id, text, {
        onEvent: handleSseEvent,
      });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to send message");
    } finally {
      setIsStreaming(false);
      setActiveNode(null);
      setStreamingReply("");
      setOptimisticUserMsg(null);
      await refreshThreadQueries(activeThread.id);
    }
  };

  const handleResumeDecision = async (decision: ResumeDecisionInput) => {
    if (!activeThread || isStreaming) return;
    setStreamingReply("");
    setActiveNode("human_review");
    setIsStreaming(true);

    try {
      await messagesApi.streamResume(activeThread.id, decision, {
        onEvent: handleSseEvent,
      });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to resume review");
    } finally {
      setIsStreaming(false);
      setActiveNode(null);
      setStreamingReply("");
      await refreshThreadQueries(activeThread.id);
    }
  };

  const pendingInterrupt = threadState?.has_pending_interrupt
    ? threadState.interrupt_payload
    : null;

  return (
    <div className="flex h-screen w-full overflow-hidden bg-[var(--bg)] text-[var(--text)]">
      <ThreadSidebar
        threads={threads}
        activeThreadId={activeThread?.id ?? null}
        searchQuery={searchQuery}
        showArchived={showArchived}
        isLoading={threadsLoading}
        settings={settings}
        mobileOpen={mobileSidebarOpen}
        onCloseMobile={() => setMobileSidebarOpen(false)}
        onSearchChange={setSearchQuery}
        onToggleArchived={() => setShowArchived((prev) => !prev)}
        onOpenNewThread={() => setNewDialogOpen(true)}
        onOpenSettings={() => setSettingsOpen(true)}
        onSelectThread={(id) => setSelectedThreadId(id)}
        onRenameThread={handleRename}
        onTogglePin={handleTogglePin}
        onToggleArchive={handleToggleArchive}
        onRequestDelete={(thread) => setDeleteTarget(thread)}
      />

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-[var(--border)] px-4 py-3 md:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileSidebarOpen(true)}
              aria-label="Open sidebar"
              className="rounded-lg p-1.5 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] md:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>

            {activeThread ? (
              <div className="flex min-w-0 items-center gap-2.5">
                {editingHeaderTitle ? (
                  <input
                    autoFocus
                    value={headerTitleDraft}
                    onChange={(e) => setHeaderTitleDraft(e.target.value)}
                    onBlur={commitHeaderRename}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        void commitHeaderRename();
                      } else if (e.key === "Escape") {
                        setEditingHeaderTitle(false);
                        setHeaderTitleDraft(activeThread.title);
                      }
                    }}
                    className="rounded-lg border border-[var(--accent)] bg-[var(--surface)] px-2.5 py-1 text-sm font-semibold outline-none"
                  />
                ) : (
                  <button
                    type="button"
                    onClick={() => setEditingHeaderTitle(true)}
                    className="group flex min-w-0 items-center gap-1.5 text-left"
                    title="Click to rename thread"
                  >
                    <h1 className="truncate text-base font-semibold">{activeThread.title}</h1>
                    <Pencil className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)] opacity-0 transition group-hover:opacity-100" />
                  </button>
                )}

                <span
                  className={cn(
                    "shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium",
                    activeThread.mode === "series"
                      ? "border border-[var(--gold-border)] bg-[var(--gold-soft)] text-[var(--gold)]"
                      : "bg-[var(--accent-soft)] text-[var(--accent)]"
                  )}
                >
                  {activeThread.mode === "series"
                    ? `Series · ${activeThread.series_total_days ?? 100} days`
                    : "Quick post"}
                </span>
              </div>
            ) : (
              <h1 className="text-base font-semibold">Workspace</h1>
            )}
          </div>

          <div className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
            <span className="hidden items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1 sm:inline-flex">
              <ShieldCheck className="h-3.5 w-3.5 text-[var(--accent)]" />
              Isolated thread memory
            </span>
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle light or dark mode"
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1 font-medium text-[var(--text)] transition hover:border-[var(--gold-border)] hover:text-[var(--gold)]"
            >
              {theme === "dark" ? (
                <>
                  <Sun className="h-3.5 w-3.5 text-[var(--gold)]" />
                  <span>Light mode</span>
                </>
              ) : (
                <>
                  <Moon className="h-3.5 w-3.5 text-[var(--accent)]" />
                  <span>Dark mode</span>
                </>
              )}
            </button>
          </div>
        </header>

        {activeThread ? (
          <div className="flex min-h-0 flex-1 flex-col">
            <div className="flex-1 overflow-y-auto px-4 py-6 md:px-8">
              <div className="mx-auto max-w-3xl space-y-4">
                {messages.length === 0 && !optimisticUserMsg && (
                  <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 text-sm text-[var(--text-muted)]">
                    <p className="font-medium text-[var(--text)]">
                      {activeThread.mode === "series"
                        ? `Series ready (${activeThread.series_niche || activeThread.title})`
                        : "Quick-post thread ready"}
                    </p>
                    <p className="mt-1">
                      Ask me to write a LinkedIn post (e.g. &ldquo;Write a post about RAG chunking&rdquo;)
                      or ask a writing question (e.g. &ldquo;What hooks work well for technical posts?&rdquo;).
                    </p>
                  </div>
                )}

                {messages.map((msg: ChatMessage) => {
                  let meta: Record<string, unknown> | null = null;
                  if (msg.meta_json) {
                    try {
                      meta = JSON.parse(msg.meta_json) as Record<string, unknown>;
                    } catch {
                      meta = null;
                    }
                  }

                  const isUser = msg.role === "user";
                  return (
                    <div
                      key={msg.id}
                      className={cn("flex", isUser ? "justify-end" : "justify-start")}
                    >
                      <div
                        className={cn(
                          "max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed",
                          isUser
                            ? "border border-[var(--gold-border)] bg-[var(--accent)] text-[var(--accent-foreground)]"
                            : "border border-[var(--border)] bg-[var(--surface)] text-[var(--text)]"
                        )}
                      >
                        {meta?.type === "draft_card" ? (
                          <div className="space-y-2">
                            <div className="flex items-center gap-2 text-xs font-semibold text-[var(--gold)]">
                              <Sparkles className="h-3.5 w-3.5" />
                              <span>Draft v{String(meta.version ?? 1)} ready for review</span>
                            </div>
                            <p className="whitespace-pre-wrap text-xs text-[var(--text-muted)]">
                              {String(meta.preview ?? msg.content)}
                            </p>
                          </div>
                        ) : (
                          <p className="whitespace-pre-wrap">{msg.content}</p>
                        )}
                      </div>
                    </div>
                  );
                })}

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
                      <p className="whitespace-pre-wrap">{streamingReply}</p>
                    </div>
                  </div>
                )}

                {pendingInterrupt && (
                  <div className="rounded-2xl border border-[var(--gold-border)] bg-[var(--surface)] p-5 shadow-md">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="h-2 w-2 rounded-full bg-[var(--gold)]" />
                        <span className="text-sm font-semibold text-[var(--gold)]">
                          Pending Human Review · v{pendingInterrupt.draft_version ?? 1}
                        </span>
                      </div>
                      <span className="text-xs text-[var(--text-muted)]">
                        {pendingInterrupt.char_count ?? (pendingInterrupt.draft?.length || 0)} /{" "}
                        {pendingInterrupt.char_limit ?? 3000} chars
                      </span>
                    </div>

                    <pre className="max-h-72 overflow-y-auto whitespace-pre-wrap rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4 font-sans text-sm leading-relaxed">
                      {pendingInterrupt.draft}
                    </pre>

                    {pendingInterrupt.sources && pendingInterrupt.sources.length > 0 && (
                      <div className="mt-3 text-xs text-[var(--text-muted)]">
                        Sources ({pendingInterrupt.sources.length}):{" "}
                        {pendingInterrupt.sources.map((s) => `[${s.id}] ${s.title}`).join(" · ")}
                      </div>
                    )}

                    <div className="mt-4 flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={isStreaming}
                        onClick={() => void handleResumeDecision({ action: "save_only" })}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-3.5 py-2 text-xs font-medium text-[var(--accent-foreground)] transition hover:bg-[var(--accent-hover)] disabled:opacity-50"
                      >
                        <Check className="h-3.5 w-3.5" />
                        Save as approved
                      </button>
                      <button
                        type="button"
                        disabled={isStreaming}
                        onClick={() =>
                          void handleResumeDecision({
                            action: "approve",
                            confirm_publish: true,
                          })
                        }
                        className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--gold-border)] bg-[var(--gold-soft)] px-3.5 py-2 text-xs font-medium text-[var(--gold)] transition hover:opacity-90 disabled:opacity-50"
                      >
                        <Sparkles className="h-3.5 w-3.5" />
                        Approve & Publish (Dry Run)
                      </button>
                      <button
                        type="button"
                        disabled={isStreaming}
                        onClick={() => void handleResumeDecision({ action: "reject" })}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border)] px-3.5 py-2 text-xs font-medium text-[var(--danger)] transition hover:bg-red-500/10 disabled:opacity-50"
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        Reject
                      </button>
                    </div>
                  </div>
                )}

                <div ref={chatBottomRef} />
              </div>
            </div>

            <div className="border-t border-[var(--border)] bg-[var(--bg)] px-4 py-3 md:px-8">
              <div className="mx-auto max-w-3xl space-y-2">
                {activeNode && (
                  <div className="inline-flex items-center gap-2 rounded-full border border-[var(--gold-border)] bg-[var(--surface)] px-3 py-1 text-xs text-[var(--gold)]">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    <span>{NODE_LABELS[activeNode] || activeNode}</span>
                  </div>
                )}

                {pendingInterrupt && !isStreaming && (
                  <div className="rounded-lg border border-[var(--gold-border)] bg-[var(--gold-soft)] px-3 py-1.5 text-xs text-[var(--gold)]">
                    Your message will be sent as feedback to revise the pending draft.
                  </div>
                )}

                <form onSubmit={handleSendMessage} className="flex items-end gap-2">
                  <textarea
                    rows={2}
                    value={composerText}
                    onChange={(e) => setComposerText(e.target.value)}
                    onKeyDown={(e) => {
                      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
                        e.preventDefault();
                        void handleSendMessage();
                      }
                    }}
                    placeholder={
                      pendingInterrupt
                        ? "Send feedback to regenerate the draft (Ctrl+Enter to send)..."
                        : "Ask Threadly to write a LinkedIn post or brainstorm ideas (Ctrl+Enter to send)..."
                    }
                    className="min-h-[52px] flex-1 resize-none rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
                  />
                  <button
                    type="submit"
                    disabled={isStreaming || !composerText.trim()}
                    aria-label="Send message"
                    className="flex h-[52px] items-center gap-1.5 rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-4 text-sm font-medium text-[var(--accent-foreground)] transition hover:bg-[var(--accent-hover)] disabled:opacity-50"
                  >
                    {isStreaming ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Send className="h-4 w-4" />
                    )}
                    <span className="hidden sm:inline">Send</span>
                  </button>
                </form>
              </div>
            </div>
          </div>
        ) : (
          <div className="flex flex-1 items-center justify-center p-6">
            <div className="max-w-md text-center">
              <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--gold-border)] bg-[var(--accent-soft)] text-[var(--gold)]">
                <Sparkles className="h-6 w-6" />
              </div>
              <h2 className="text-xl font-semibold">Welcome to Threadly</h2>
              <p className="mt-2 text-sm text-[var(--text-muted)]">
                Create a Quick-post thread for standalone LinkedIn posts or a Series thread for a
                multi-day campaign. Each thread keeps its own isolated memory.
              </p>
              <button
                type="button"
                onClick={() => setNewDialogOpen(true)}
                className="mt-5 rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-5 py-2.5 text-sm font-medium text-[var(--accent-foreground)] shadow-sm transition hover:bg-[var(--accent-hover)]"
              >
                Create your first thread
              </button>
            </div>
          </div>
        )}
      </main>

      <NewThreadDialog
        open={newDialogOpen}
        isSubmitting={createMutation.isPending}
        onClose={() => setNewDialogOpen(false)}
        onCreate={async (payload) => {
          await createMutation.mutateAsync(payload);
        }}
      />

      <SettingsDialog open={settingsOpen} onClose={() => setSettingsOpen(false)} />

      {deleteTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs"
          onClick={() => setDeleteTarget(null)}
        >
          <div
            role="dialog"
            aria-modal="true"
            className="w-full max-w-sm rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 className="text-base font-semibold">Delete thread?</h3>
            <p className="mt-2 text-xs leading-relaxed text-[var(--text-muted)]">
              This will permanently delete{" "}
              <strong className="text-[var(--text)]">{deleteTarget.title}</strong> and all of its
              messages, drafts, posts, images, and checkpoints.
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="rounded-xl border border-[var(--border)] px-3.5 py-1.5 text-xs text-[var(--text-muted)] hover:bg-[var(--surface-hover)]"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deleteMutation.isPending}
                onClick={() => deleteMutation.mutate(deleteTarget.id)}
                className="rounded-xl bg-[var(--danger)] px-3.5 py-1.5 text-xs font-medium text-white hover:opacity-90 disabled:opacity-50"
              >
                {deleteMutation.isPending ? "Deleting..." : "Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

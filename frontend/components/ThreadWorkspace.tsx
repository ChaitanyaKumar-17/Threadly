"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CalendarDays,
  Download,
  Eye,
  Loader2,
  Menu,
  Moon,
  PanelLeftOpen,
  Paperclip,
  Pencil,
  Send,
  SlidersHorizontal,
  Sparkles,
  Sun,
  X,
} from "lucide-react";
import { toast } from "sonner";

import { ChatStream } from "@/components/ChatStream";
import { ConvertToSeriesDialog } from "@/components/ConvertToSeriesDialog";
import { NewThreadDialog } from "@/components/NewThreadDialog";
import { OutlineEditor } from "@/components/OutlineEditor";
import { PostsTimeline } from "@/components/PostsTimeline";
import { QuickActionChips } from "@/components/QuickActionChips";
import { ReviewDrawer } from "@/components/ReviewDrawer";
import { SearchPage } from "@/components/SearchPage";
import { SeriesBar, parseSeriesOutline } from "@/components/SeriesBar";
import { SettingsDialog } from "@/components/SettingsDialog";
import { ThreadSettingsDialog } from "@/components/ThreadSettingsDialog";
import { ThreadSidebar } from "@/components/ThreadSidebar";
import { WorkflowStepper } from "@/components/WorkflowStepper";
import { useTheme } from "@/components/providers";
import {
  exportApi,
  imagesApi,
  linkedinApi,
  messagesApi,
  postsApi,
  settingsApi,
  threadsApi,
} from "@/lib/api";
import type {
  ConvertToSeriesInput,
  InterruptPayload,
  OutlineItem,
  ResumeDecisionInput,
  Thread,
  ThreadCreateInput,
  ThreadStateResponse,
} from "@/lib/types";
import { cn } from "@/lib/utils";

export function ThreadWorkspace() {
  const queryClient = useQueryClient();
  const { theme, toggleTheme } = useTheme();
  const [selectedThreadId, setSelectedThreadId] = useState<number | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [newDialogOpen, setNewDialogOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Thread | null>(null);
  const [editingHeaderTitle, setEditingHeaderTitle] = useState(false);
  const [headerTitleDraft, setHeaderTitleDraft] = useState("");

  // Chat & SSE streaming state
  const [composerText, setComposerText] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [busyPostId, setBusyPostId] = useState<number | null>(null);
  const [publishingPostId, setPublishingPostId] = useState<number | null>(null);
  const [activeNode, setActiveNode] = useState<string | null>(null);
  const [completedNodes, setCompletedNodes] = useState<string[]>([]);
  const [streamingReply, setStreamingReply] = useState("");
  const [optimisticUserMsg, setOptimisticUserMsg] = useState<string | null>(null);
  const [isUploadingImage, setIsUploadingImage] = useState(false);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);
  const composerFileInputRef = useRef<HTMLInputElement | null>(null);

  // Review drawer, series & thread overrides state
  const [reviewOpen, setReviewOpen] = useState(false);
  const [reviewPostId, setReviewPostId] = useState<number | null>(null);
  const reviewOpenRef = useRef(false);
  const reviewPostIdRef = useRef<number | null>(null);
  const [threadSettingsOpen, setThreadSettingsOpen] = useState(false);
  const [outlineEditorOpen, setOutlineEditorOpen] = useState(false);
  const [convertSeriesOpen, setConvertSeriesOpen] = useState(false);
  const [globalSearchOpen, setGlobalSearchOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<"chat" | "posts">("chat");

  const { data: threads = [], isLoading: threadsLoading } = useQuery({
    queryKey: ["threads", showArchived, searchQuery],
    queryFn: () => threadsApi.list({ archived: showArchived, q: searchQuery }),
  });

  const { data: settings } = useQuery({
    queryKey: ["settings"],
    queryFn: () => settingsApi.get(),
  });

  const { data: linkedinStatus } = useQuery({
    queryKey: ["linkedin-status"],
    queryFn: () => linkedinApi.status(),
  });

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("linkedin") === "connected") {
      toast.success("LinkedIn account connected");
      void queryClient.invalidateQueries({ queryKey: ["linkedin-status"] });
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
      window.history.replaceState({}, "", window.location.pathname);
    } else if (params.get("linkedin_error")) {
      toast.error(`LinkedIn connection failed: ${params.get("linkedin_error")}`);
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, [queryClient]);

  const activeThread =
    threads.find((t) => t.id === selectedThreadId) ?? threads[0] ?? null;

  const { data: messages = [] } = useQuery({
    queryKey: ["messages", activeThread?.id],
    queryFn: () => messagesApi.list(activeThread!.id),
    enabled: Boolean(activeThread?.id),
  });

  const { data: posts = [] } = useQuery({
    queryKey: ["posts", activeThread?.id],
    queryFn: () => postsApi.listForThread(activeThread!.id),
    enabled: Boolean(activeThread?.id),
  });

  const { data: threadState } = useQuery({
    queryKey: ["thread-state", activeThread?.id],
    queryFn: () => messagesApi.getState(activeThread!.id),
    enabled: Boolean(activeThread?.id),
  });

  const { data: stagedImages = [] } = useQuery({
    queryKey: ["staged-images", activeThread?.id],
    queryFn: () => imagesApi.listForThread(activeThread!.id, true),
    enabled: Boolean(activeThread?.id),
  });

  useEffect(() => {
    if (activeThread) {
      setHeaderTitleDraft(activeThread.title);
    }
    setReviewOpen(false);
    setReviewPostId(null);
  }, [activeThread?.id]);

  useEffect(() => {
    reviewOpenRef.current = reviewOpen;
    reviewPostIdRef.current = reviewPostId;
  }, [reviewOpen, reviewPostId]);

  useEffect(() => {
    if (activeThread) {
      setHeaderTitleDraft(activeThread.title);
    }
  }, [activeThread?.title]);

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

  const forkMutation = useMutation({
    mutationFn: (id: number) => threadsApi.fork(id),
    onSuccess: (forked) => {
      void queryClient.invalidateQueries({ queryKey: ["threads"] });
      setShowArchived(false);
      setSelectedThreadId(forked.id);
      toast.success(`Forked "${forked.title}"`);
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const handleForkThread = async (thread: Thread) => {
    await forkMutation.mutateAsync(thread.id);
  };

  const outlineMutation = useMutation({
    mutationFn: ({ id, items }: { id: number; items: OutlineItem[] }) =>
      threadsApi.updateOutline(id, items),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["threads"] });
      toast.success("Series outline saved");
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const convertSeriesMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: ConvertToSeriesInput }) =>
      threadsApi.convertToSeries(id, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["threads"] });
      toast.success("Converted thread to Series");
    },
    onError: (err: Error) => toast.error(err.message),
  });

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

  const refreshThreadQueries = async (threadId: number) => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["messages", threadId] }),
      queryClient.invalidateQueries({ queryKey: ["posts", threadId] }),
      queryClient.invalidateQueries({ queryKey: ["thread-state", threadId] }),
      queryClient.invalidateQueries({ queryKey: ["staged-images", threadId] }),
      queryClient.invalidateQueries({ queryKey: ["threads"] }),
    ]);
  };

  const handleComposerFiles = async (fileList: FileList | null) => {
    if (!activeThread || !fileList || fileList.length === 0) return;
    setIsUploadingImage(true);
    try {
      for (const file of Array.from(fileList)) {
        await imagesApi.uploadToThread(activeThread.id, file);
      }
      await refreshThreadQueries(activeThread.id);
      toast.success(
        pendingInterrupt
          ? "Image attached to current draft"
          : "Image staged for your next post"
      );
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Image upload failed");
    } finally {
      setIsUploadingImage(false);
    }
  };

  const handleUploadPostImages = async (postId: number, files: File[]) => {
    if (!activeThread) return;
    setIsUploadingImage(true);
    try {
      for (const file of files) {
        await imagesApi.uploadToPost(postId, file);
      }
      await refreshThreadQueries(activeThread.id);
      toast.success(`Uploaded ${files.length} image${files.length === 1 ? "" : "s"}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Image upload failed");
    } finally {
      setIsUploadingImage(false);
    }
  };

  const handleReorderImages = async (postId: number, imageIds: number[]) => {
    if (!activeThread) return;
    try {
      await imagesApi.reorderForPost(postId, imageIds);
      await refreshThreadQueries(activeThread.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to reorder images");
    }
  };

  const handleUpdateImageAlt = async (imageId: number, altText: string) => {
    if (!activeThread) return;
    try {
      await imagesApi.update(imageId, { alt_text: altText });
      await refreshThreadQueries(activeThread.id);
      toast.success("Alt text saved");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to update alt text");
    }
  };

  const handleDeleteImage = async (imageId: number) => {
    if (!activeThread) return;
    try {
      await imagesApi.remove(imageId);
      await refreshThreadQueries(activeThread.id);
      toast.success("Image removed");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to remove image");
    }
  };

  const handleSseEvent = (eventName: string, data: Record<string, unknown>) => {
    if (eventName === "node_started" && typeof data.node === "string") {
      setActiveNode(data.node);
    } else if (eventName === "node_finished" && typeof data.node === "string") {
      const node = data.node;
      setCompletedNodes((prev) => (prev.includes(node) ? prev : [...prev, node]));
    } else if (eventName === "token" && typeof data.text === "string") {
      setStreamingReply((prev) => prev + data.text);
    } else if (eventName === "interrupt") {
      setActiveNode("human_review");
      const postId = typeof data.post_id === "number" ? data.post_id : null;
      if (activeThread && typeof data.draft === "string") {
        queryClient.setQueryData<ThreadStateResponse>(
          ["thread-state", activeThread.id],
          (prev) => ({
            thread_id: activeThread.id,
            lg_thread_id: prev?.lg_thread_id ?? activeThread.lg_thread_id,
            has_pending_interrupt: true,
            interrupt_payload: data as unknown as InterruptPayload,
            current_post: prev?.current_post ?? null,
          })
        );
      }
      const inspectingOtherPost =
        reviewOpenRef.current &&
        reviewPostIdRef.current !== null &&
        postId !== null &&
        reviewPostIdRef.current !== postId;
      if (inspectingOtherPost) {
        toast.success("New draft is ready for review");
      } else {
        setReviewPostId(postId);
        setReviewOpen(true);
      }
    } else if (eventName === "open_review") {
      setReviewOpen(true);
    } else if (eventName === "error" && typeof data.detail === "string") {
      toast.error(data.detail);
    }
  };

  const sendMessageText = async (textToSend: string) => {
    if (!activeThread || isStreaming) return;
    const text = textToSend.trim();
    if (!text) return;

    const currentPendingPostId = threadState?.has_pending_interrupt
      ? (threadState.interrupt_payload?.post_id ?? -1)
      : null;

    setComposerText("");
    setOptimisticUserMsg(text);
    setStreamingReply("");
    setActiveNode("load_context");
    setCompletedNodes([]);
    setIsStreaming(true);
    if (currentPendingPostId !== null) {
      setBusyPostId(currentPendingPostId);
    }

    try {
      await messagesApi.streamMessage(activeThread.id, text, {
        onEvent: handleSseEvent,
      });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to send message");
    } finally {
      setIsStreaming(false);
      setBusyPostId(null);
      setActiveNode(null);
      setCompletedNodes([]);
      setStreamingReply("");
      setOptimisticUserMsg(null);
      await refreshThreadQueries(activeThread.id);
    }
  };

  const handleSendMessage = async (e?: React.FormEvent) => {
    e?.preventDefault();
    await sendMessageText(composerText);
  };

  const handleSaveEdit = async (postId: number, finalText: string) => {
    if (!activeThread) return;
    try {
      await postsApi.update(postId, { final_text: finalText });
      await refreshThreadQueries(activeThread.id);
      toast.success("Edit saved to version history");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to save edit");
    }
  };

  const handlePublishSavedPost = async (postId: number) => {
    if (!activeThread || publishingPostId !== null) return;
    setPublishingPostId(postId);
    setBusyPostId(postId);
    try {
      const res = await postsApi.publish(postId, true);
      await refreshThreadQueries(activeThread.id);
      toast.success(res.message);
      if (!res.dry_run) {
        setReviewOpen(false);
        setReviewPostId(null);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to publish post");
    } finally {
      setPublishingPostId(null);
      setBusyPostId(null);
    }
  };

  const handleResumeDecision = async (decision: ResumeDecisionInput): Promise<boolean> => {
    if (!activeThread || isStreaming) return false;
    const targetId =
      reviewPostId ?? pendingInterrupt?.post_id ?? threadState?.current_post?.id ?? -1;
    setStreamingReply("");
    setActiveNode("human_review");
    setCompletedNodes([]);
    setIsStreaming(true);
    setBusyPostId(targetId);

    let hitInterruptAgain = false;
    let hadError = false;
    try {
      await messagesApi.streamResume(activeThread.id, decision, {
        onEvent: (eventName, data) => {
          if (eventName === "interrupt") hitInterruptAgain = true;
          if (eventName === "error") hadError = true;
          handleSseEvent(eventName, data);
        },
      });
      if (!hitInterruptAgain && !hadError) {
        setReviewOpen(false);
      }
      return !hadError;
    } catch (err) {
      hadError = true;
      toast.error(err instanceof Error ? err.message : "Failed to resume review");
      return false;
    } finally {
      setIsStreaming(false);
      setBusyPostId(null);
      setActiveNode(null);
      setCompletedNodes([]);
      setStreamingReply("");
      await refreshThreadQueries(activeThread.id);
    }
  };

  const pendingInterrupt = threadState?.has_pending_interrupt
    ? threadState.interrupt_payload
    : null;

  const targetReviewPostId =
    reviewPostId ?? pendingInterrupt?.post_id ?? threadState?.current_post?.id ?? null;

  const reviewedPost =
    targetReviewPostId === null
      ? null
      : posts.find((p) => p.id === targetReviewPostId) ??
        (threadState?.current_post?.id === targetReviewPostId
          ? threadState.current_post
          : null);

  const activeReviewedPostId = reviewedPost?.id ?? pendingInterrupt?.post_id ?? null;
  const isReviewBusy =
    busyPostId !== null &&
    (activeReviewedPostId === null || busyPostId === -1 || activeReviewedPostId === busyPostId);

  return (
    <div className="flex h-screen w-full overflow-hidden bg-[var(--bg)] text-[var(--text)]">
      <ThreadSidebar
        threads={threads}
        activeThreadId={activeThread?.id ?? null}
        searchQuery={searchQuery}
        showArchived={showArchived}
        isLoading={threadsLoading}
        settings={settings}
        linkedinStatus={linkedinStatus}
        mobileOpen={mobileSidebarOpen}
        desktopCollapsed={sidebarCollapsed}
        onCloseMobile={() => setMobileSidebarOpen(false)}
        onToggleDesktopCollapse={() => setSidebarCollapsed((prev) => !prev)}
        onSearchChange={setSearchQuery}
        onToggleArchived={() => setShowArchived((prev) => !prev)}
        onOpenNewThread={() => setNewDialogOpen(true)}
        onOpenGlobalSearch={() => setGlobalSearchOpen(true)}
        onOpenSettings={() => setSettingsOpen(true)}
        onSelectThread={(id) => setSelectedThreadId(id)}
        onRenameThread={handleRename}
        onTogglePin={handleTogglePin}
        onToggleArchive={handleToggleArchive}
        onForkThread={handleForkThread}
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
            {sidebarCollapsed && (
              <button
                type="button"
                onClick={() => setSidebarCollapsed(false)}
                aria-label="Expand sidebar"
                title="Expand sidebar"
                className="hidden rounded-lg p-1.5 text-[var(--text-muted)] transition hover:bg-[var(--surface-hover)] hover:text-[var(--text)] md:inline-flex"
              >
                <PanelLeftOpen className="h-4 w-4" />
              </button>
            )}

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
            {activeThread && (
              <div className="flex items-center rounded-full border border-[var(--border)] bg-[var(--surface)] p-0.5">
                <button
                  type="button"
                  onClick={() => setActiveTab("chat")}
                  className={cn(
                    "rounded-full px-2.5 py-0.5 text-xs font-medium transition",
                    activeTab === "chat"
                      ? "bg-[var(--accent)] text-[var(--accent-foreground)]"
                      : "text-[var(--text-muted)] hover:text-[var(--text)]"
                  )}
                >
                  Chat
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab("posts")}
                  className={cn(
                    "rounded-full px-2.5 py-0.5 text-xs font-medium transition",
                    activeTab === "posts"
                      ? "bg-[var(--accent)] text-[var(--accent-foreground)]"
                      : "text-[var(--text-muted)] hover:text-[var(--text)]"
                  )}
                >
                  Posts ({posts.length})
                </button>
              </div>
            )}
            {activeThread && activeThread.mode === "chat" && (
              <button
                type="button"
                onClick={() => setConvertSeriesOpen(true)}
                className="hidden items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1 font-medium text-[var(--text-muted)] transition hover:border-[var(--gold-border)] hover:text-[var(--gold)] md:inline-flex"
              >
                <CalendarDays className="h-3.5 w-3.5" />
                <span>Convert to series</span>
              </button>
            )}
            {activeThread && (
              <button
                type="button"
                onClick={() => setThreadSettingsOpen(true)}
                title="Thread overrides & isolated memory"
                className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1 font-medium text-[var(--text-muted)] transition hover:border-[var(--gold-border)] hover:text-[var(--gold)]"
              >
                <SlidersHorizontal className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Memory</span>
              </button>
            )}
            {activeThread && (
              <a
                href={exportApi.threadUrl(activeThread.id, "md")}
                title="Export thread as Markdown"
                className="hidden items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1 font-medium text-[var(--text-muted)] transition hover:border-[var(--gold-border)] hover:text-[var(--gold)] lg:inline-flex"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Export</span>
              </a>
            )}
            {pendingInterrupt && (
              <button
                type="button"
                onClick={() => {
                  setReviewPostId(pendingInterrupt.post_id ?? null);
                  setReviewOpen(true);
                }}
                className="inline-flex items-center gap-1.5 rounded-full border border-[var(--gold-border)] bg-[var(--gold-soft)] px-3 py-1 font-medium text-[var(--gold)] transition hover:opacity-90"
              >
                <Eye className="h-3.5 w-3.5" />
                <span>Review pending draft</span>
              </button>
            )}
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
            <SeriesBar
              thread={activeThread}
              posts={posts}
              disabled={isStreaming || Boolean(pendingInterrupt)}
              onNextDay={() => {
                setActiveTab("chat");
                void sendMessageText("Next day");
              }}
              onOpenOutline={() => setOutlineEditorOpen(true)}
            />

            {activeTab === "posts" ? (
              <PostsTimeline
                posts={posts}
                dryRun={settings?.dry_run ?? true}
                isPublishing={publishingPostId !== null}
                onOpenReview={(postId) => {
                  setReviewPostId(postId);
                  setReviewOpen(true);
                }}
                onPublishPost={handlePublishSavedPost}
              />
            ) : (
              <>
                <ChatStream
                  thread={activeThread}
                  messages={messages}
                  posts={posts}
                  pendingPostId={pendingInterrupt?.post_id ?? null}
                  optimisticUserMsg={optimisticUserMsg}
                  streamingReply={streamingReply}
                  onOpenReview={(postId) => {
                    setReviewPostId(postId);
                    setReviewOpen(true);
                  }}
                />

                <div className="border-t border-[var(--border)] bg-[var(--bg)] px-4 py-3 md:px-8">
                  <div className="mx-auto max-w-3xl space-y-2.5">
                    <WorkflowStepper
                      activeNode={activeNode}
                      completedNodes={completedNodes}
                    />

                    {pendingInterrupt && !isStreaming && (
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--gold-border)] bg-[var(--gold-soft)] px-3 py-2 text-xs text-[var(--gold)]">
                        <span>
                          Your message will be sent as feedback on the current draft.
                        </span>
                        <button
                          type="button"
                          onClick={() => {
                            setReviewPostId(pendingInterrupt.post_id ?? null);
                            setReviewOpen(true);
                          }}
                          className="font-semibold underline underline-offset-2"
                        >
                          Open review drawer
                        </button>
                      </div>
                    )}

                    <QuickActionChips
                      mode={activeThread.mode}
                      hasPendingDraft={Boolean(pendingInterrupt)}
                      disabled={isStreaming}
                      onSelect={(prompt, immediate) => {
                        if (immediate) {
                          void sendMessageText(prompt);
                        } else {
                          setComposerText(prompt);
                          composerRef.current?.focus();
                        }
                      }}
                    />

                    {stagedImages.length > 0 && (
                      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3 py-2">
                        <span className="text-[11px] font-medium text-[var(--gold)]">
                          Staged for next post:
                        </span>
                        {stagedImages.map((img) => (
                          <div key={img.id} className="relative">
                            {/* eslint-disable-next-line @next/next/no-img-element */}
                            <img
                              src={imagesApi.fileUrl(img.id)}
                              alt={img.alt_text || img.filename}
                              className="h-10 w-10 rounded-lg border border-[var(--border)] object-cover"
                            />
                            <button
                              type="button"
                              onClick={() => void handleDeleteImage(img.id)}
                              aria-label="Remove staged image"
                              className="absolute -right-1.5 -top-1.5 rounded-full bg-[var(--danger)] p-0.5 text-white"
                            >
                              <X className="h-2.5 w-2.5" />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}

                    <form onSubmit={handleSendMessage} className="flex items-end gap-2">
                      <input
                        ref={composerFileInputRef}
                        type="file"
                        multiple
                        accept="image/jpeg,image/png,image/gif"
                        className="hidden"
                        onChange={(e) => {
                          void handleComposerFiles(e.target.files);
                          e.target.value = "";
                        }}
                      />
                      <button
                        type="button"
                        disabled={isStreaming || isUploadingImage}
                        onClick={() => composerFileInputRef.current?.click()}
                        title="Attach images (JPEG, PNG, GIF)"
                        aria-label="Attach images"
                        className="flex h-[52px] items-center justify-center rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3.5 text-[var(--text-muted)] transition hover:border-[var(--gold-border)] hover:text-[var(--gold)] disabled:opacity-50"
                      >
                        {isUploadingImage ? (
                          <Loader2 className="h-4 w-4 animate-spin" />
                        ) : (
                          <Paperclip className="h-4 w-4" />
                        )}
                      </button>
                      <textarea
                        ref={composerRef}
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
                            ? "Send feedback on the current draft (Ctrl+Enter to send)..."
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
              </>
            )}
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

      <ReviewDrawer
        open={reviewOpen}
        post={reviewedPost}
        pendingInterrupt={pendingInterrupt}
        dryRun={settings?.dry_run ?? true}
        isBusy={isReviewBusy}
        isUploadingImage={isUploadingImage}
        onClose={() => {
          setReviewOpen(false);
          setReviewPostId(null);
        }}
        onSaveEdit={handleSaveEdit}
        onPublishSavedPost={handlePublishSavedPost}
        onUploadPostImages={handleUploadPostImages}
        onReorderImages={handleReorderImages}
        onUpdateImageAltText={handleUpdateImageAlt}
        onDeleteImage={handleDeleteImage}
        onResume={handleResumeDecision}
      />

      <NewThreadDialog
        open={newDialogOpen}
        isSubmitting={createMutation.isPending}
        onClose={() => setNewDialogOpen(false)}
        onCreate={async (payload) => {
          await createMutation.mutateAsync(payload);
        }}
      />

      <SettingsDialog open={settingsOpen} onClose={() => setSettingsOpen(false)} />

      <SearchPage
        open={globalSearchOpen}
        onClose={() => setGlobalSearchOpen(false)}
        onSelectThread={(threadId) => {
          setShowArchived(false);
          setSelectedThreadId(threadId);
        }}
      />

      <ThreadSettingsDialog
        open={threadSettingsOpen}
        thread={activeThread}
        isSaving={updateMutation.isPending}
        onClose={() => setThreadSettingsOpen(false)}
        onSave={async (payload) => {
          if (!activeThread) return;
          await updateMutation.mutateAsync({
            id: activeThread.id,
            payload,
          });
          toast.success("Thread overrides saved");
        }}
      />

      {activeThread && (
        <OutlineEditor
          open={outlineEditorOpen}
          totalDays={activeThread.series_total_days ?? 100}
          initialOutline={parseSeriesOutline(activeThread.series_outline_json)}
          isSaving={outlineMutation.isPending}
          isGenerating={isStreaming}
          onClose={() => setOutlineEditorOpen(false)}
          onSave={async (items) => {
            await outlineMutation.mutateAsync({ id: activeThread.id, items });
          }}
          onGenerateWithAi={() => {
            setActiveTab("chat");
            void sendMessageText(
              `Create a ${activeThread.series_total_days ?? 100}-day outline for ${
                activeThread.series_niche || activeThread.title
              }`
            );
          }}
        />
      )}

      <ConvertToSeriesDialog
        open={convertSeriesOpen}
        thread={activeThread}
        isSubmitting={convertSeriesMutation.isPending}
        onClose={() => setConvertSeriesOpen(false)}
        onConvert={async (payload) => {
          if (!activeThread) return;
          await convertSeriesMutation.mutateAsync({ id: activeThread.id, payload });
        }}
      />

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

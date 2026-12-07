"use client";

import { useEffect, useState } from "react";
import {
  Check,
  ExternalLink,
  Loader2,
  RefreshCw,
  Search,
  Send,
  Wand2,
  X,
  XCircle,
} from "lucide-react";

import { CritiquePanel } from "@/components/CritiquePanel";
import { DraftEditor } from "@/components/DraftEditor";
import { ImageDropzone } from "@/components/ImageDropzone";
import { ImageGrid } from "@/components/ImageGrid";
import { LinkedInPreview } from "@/components/LinkedInPreview";
import { PublishConfirmDialog } from "@/components/PublishConfirmDialog";
import { SourcesPanel } from "@/components/SourcesPanel";
import { StatusBadge } from "@/components/StatusBadge";
import { VersionHistory } from "@/components/VersionHistory";
import type {
  InterruptPayload,
  PostItem,
  ResumeDecisionInput,
} from "@/lib/types";
import { cn } from "@/lib/utils";

interface ReviewDrawerProps {
  open: boolean;
  post: PostItem | null;
  pendingInterrupt: InterruptPayload | null;
  dryRun: boolean;
  isBusy: boolean;
  isUploadingImage: boolean;
  onClose: () => void;
  onSaveEdit: (postId: number, text: string) => Promise<void>;
  onPublishSavedPost?: (postId: number) => Promise<void>;
  onUploadPostImages: (postId: number, files: File[]) => Promise<void>;
  onReorderImages: (postId: number, imageIds: number[]) => Promise<void>;
  onUpdateImageAltText: (imageId: number, altText: string) => Promise<void>;
  onDeleteImage: (imageId: number) => Promise<void>;
  onResume: (decision: ResumeDecisionInput) => Promise<boolean | void>;
}

type DrawerTab = "editor" | "images" | "sources" | "preview" | "iterations";

export function ReviewDrawer({
  open,
  post,
  pendingInterrupt,
  dryRun,
  isBusy,
  isUploadingImage,
  onClose,
  onSaveEdit,
  onPublishSavedPost,
  onUploadPostImages,
  onReorderImages,
  onUpdateImageAltText,
  onDeleteImage,
  onResume,
}: ReviewDrawerProps) {
  const [tab, setTab] = useState<DrawerTab>("editor");
  const [editorText, setEditorText] = useState("");
  const [savedBaseline, setSavedBaseline] = useState("");
  const [feedback, setFeedback] = useState("");
  const [selectedText, setSelectedText] = useState("");
  const [loadingLabel, setLoadingLabel] = useState("Updating draft...");
  const [isSavingInline, setIsSavingInline] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const matchingInterrupt =
    pendingInterrupt &&
    (!post || !pendingInterrupt.post_id || pendingInterrupt.post_id === post.id)
      ? pendingInterrupt
      : null;
  const isPending = Boolean(matchingInterrupt || (!pendingInterrupt && post?.status === "in_review"));

  const latestDraftText =
    matchingInterrupt?.draft ??
    post?.final_text ??
    post?.drafts?.[post.drafts.length - 1]?.text ??
    "";

  const activePostId = post?.id ?? matchingInterrupt?.post_id ?? null;

  useEffect(() => {
    setEditorText(latestDraftText);
    setSavedBaseline(latestDraftText);
    setSelectedText("");
  }, [latestDraftText, activePostId, open]);

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (activePostId && editorText !== savedBaseline && !isBusy) {
          void onSaveEdit(activePostId, editorText);
        }
      } else if (e.key === "Escape" && !confirmOpen) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, activePostId, editorText, savedBaseline, isBusy, confirmOpen, onSaveEdit, onClose]);

  if (!open || (!post && !pendingInterrupt)) return null;

  const sources = matchingInterrupt?.sources ?? post?.sources ?? [];
  const drafts = post?.drafts ?? [];
  const images = post?.images ?? [];
  const versionNumber =
    matchingInterrupt?.draft_version ??
    drafts[drafts.length - 1]?.version ??
    1;
  const isDryRunPlaceholder = Boolean(post?.linkedin_urn?.startsWith("urn:li:share:dryrun-"));
  const status = isDryRunPlaceholder
    ? "approved"
    : post?.status ?? (isPending ? "in_review" : "drafting");
  const isDirty = editorText !== savedBaseline;

  const handleSave = async () => {
    if (!activePostId || !isDirty) return;
    setIsSavingInline(true);
    try {
      await onSaveEdit(activePostId, editorText);
      setSavedBaseline(editorText);
    } finally {
      setIsSavingInline(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs">
      <div className="fixed inset-0" onClick={onClose} />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Draft review modal"
        className="relative z-10 flex h-[85vh] max-h-[820px] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-[var(--gold-border)] bg-[var(--surface)] shadow-2xl"
      >
        <div className="flex shrink-0 items-center justify-between border-b border-[var(--border)] px-5 py-4">
          <div className="flex flex-wrap items-center gap-2">
            {post?.day_number ? (
              <span className="rounded-md border border-[var(--gold-border)] bg-[var(--gold-soft)] px-2 py-0.5 text-[11px] font-semibold text-[var(--gold)]">
                Day {post.day_number}
              </span>
            ) : null}
            <h2 className="text-base font-semibold">
              Review Draft · v{versionNumber}
            </h2>
            <StatusBadge status={status} />
            {dryRun && (
              <span className="rounded border border-[var(--gold-border)] bg-[var(--gold-soft)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--gold)]">
                DRY RUN
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close review drawer"
            className="rounded-lg p-1.5 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex shrink-0 gap-1 overflow-x-auto border-b border-[var(--border)] px-5">
          {(
            [
              { id: "editor", label: "Editor" },
              { id: "images", label: `Images (${images.length})` },
              { id: "sources", label: `Sources (${sources.length})` },
              { id: "preview", label: "Preview" },
              { id: "iterations", label: `Iterations (${drafts.length})` },
            ] as const
          ).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={cn(
                "shrink-0 border-b-2 px-3 py-3 text-xs font-medium transition focus:outline-none focus-visible:text-[var(--gold)]",
                tab === item.id
                  ? "border-[var(--gold)] text-[var(--gold)]"
                  : "border-transparent text-[var(--text-muted)] hover:text-[var(--text)]"
              )}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {tab === "editor" && (
            <>
              <CritiquePanel critique={matchingInterrupt?.critique} />
              <DraftEditor
                text={editorText}
                isDirty={isDirty}
                isSaving={isSavingInline}
                isLoading={isBusy}
                loadingLabel={loadingLabel}
                readOnly={!activePostId}
                onChange={setEditorText}
                onSelectionChange={setSelectedText}
                onSaveEdit={() => void handleSave()}
              />

              {post?.linkedin_url && !isDryRunPlaceholder && (
                <a
                  href={post.linkedin_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--accent)] hover:underline"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  View post URL ({post.linkedin_urn})
                </a>
              )}
            </>
          )}

          {tab === "images" && (
            <div className="space-y-4">
              {activePostId ? (
                <ImageDropzone
                  currentCount={images.length}
                  isUploading={isUploadingImage}
                  onFilesSelected={(files) => onUploadPostImages(activePostId, files)}
                />
              ) : null}
              <ImageGrid
                images={images}
                disabled={isBusy || isUploadingImage}
                onReorder={(imageIds) =>
                  activePostId ? onReorderImages(activePostId, imageIds) : Promise.resolve()
                }
                onUpdateAltText={onUpdateImageAltText}
                onDelete={onDeleteImage}
              />
            </div>
          )}

          {tab === "sources" && <SourcesPanel sources={sources} />}

          {tab === "iterations" && (
            <VersionHistory
              key={activePostId ?? "none"}
              drafts={drafts}
              currentEditorText={editorText}
              onRestore={(restoredText) => {
                setEditorText(restoredText);
                setTab("editor");
              }}
            />
          )}

          {tab === "preview" && (
            <div className="space-y-3">
              <div className="text-xs font-medium text-[var(--text-muted)]">
                LinkedIn feed preview
              </div>
              <LinkedInPreview
                text={editorText}
                images={images}
                isLoading={isBusy}
                loadingLabel={loadingLabel}
              />

              {post?.linkedin_url && !isDryRunPlaceholder && (
                <a
                  href={post.linkedin_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--accent)] hover:underline"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  View post URL ({post.linkedin_urn})
                </a>
              )}
            </div>
          )}
        </div>

        {isPending && (
          <div className="shrink-0 space-y-3 border-t border-[var(--border)] bg-[var(--bg)] p-4">
            {selectedText && (
              <div className="flex items-center justify-between gap-2 rounded-lg border border-[var(--gold-border)] bg-[var(--gold-soft)] px-2.5 py-1 text-[11px] text-[var(--gold)]">
                <span className="truncate">
                  Selected excerpt ({selectedText.length} chars) will be targeted by Update
                </span>
                <button
                  type="button"
                  onClick={() => setSelectedText("")}
                  className="shrink-0 font-semibold hover:underline"
                >
                  Clear
                </button>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2 sm:flex-nowrap">
              <input
                type="text"
                disabled={isBusy}
                value={feedback}
                onChange={(e) => setFeedback(e.target.value)}
                placeholder="Instruction for Update / Regenerate / Re-research..."
                className="min-w-[180px] flex-1 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-xs outline-none focus:border-[var(--accent)] disabled:opacity-60"
              />
              <button
                type="button"
                disabled={isBusy || !feedback.trim()}
                title="Change only the requested part of the post"
                onClick={async () => {
                  const fb = feedback.trim();
                  const excerpt = selectedText;
                  setLoadingLabel("Updating selected part...");
                  const ok = await onResume({
                    action: "update",
                    feedback: fb,
                    text: editorText,
                    selected_text: excerpt || undefined,
                  });
                  if (ok !== false) setFeedback("");
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--gold-border)] bg-[var(--gold-soft)] px-3 py-2 text-xs font-medium text-[var(--gold)] transition hover:opacity-90 disabled:opacity-40"
              >
                {isBusy && loadingLabel.startsWith("Updating") ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Wand2 className="h-3.5 w-3.5" />
                )}
                Update
              </button>
              <button
                type="button"
                disabled={isBusy}
                title="Regenerate the entire post following your instruction"
                onClick={async () => {
                  const fb = feedback.trim();
                  setLoadingLabel("Regenerating draft...");
                  const ok = await onResume({
                    action: "regenerate",
                    feedback: fb || "Rewrite with a stronger hook and fresh phrasing.",
                    text: editorText,
                  });
                  if (ok !== false) setFeedback("");
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-xs font-medium text-[var(--text)] transition hover:border-[var(--gold-border)] hover:text-[var(--gold)] disabled:opacity-40"
              >
                {isBusy && loadingLabel.startsWith("Regenerating") ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <RefreshCw className="h-3.5 w-3.5" />
                )}
                Regenerate
              </button>
              <button
                type="button"
                disabled={isBusy}
                title="Run web research following your instruction and rewrite draft"
                onClick={async () => {
                  const fb = feedback.trim();
                  setLoadingLabel("Re-researching & updating draft...");
                  const ok = await onResume({
                    action: "re_research",
                    feedback: fb || undefined,
                    text: editorText,
                  });
                  if (ok !== false) setFeedback("");
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-xs font-medium text-[var(--text)] transition hover:border-[var(--accent)] hover:text-[var(--accent)] disabled:opacity-40"
              >
                {isBusy && loadingLabel.startsWith("Re-researching") ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Search className="h-3.5 w-3.5" />
                )}
                Re-research
              </button>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2">
              <button
                type="button"
                disabled={isBusy}
                onClick={() => void onResume({ action: "reject" })}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border)] px-3 py-2 text-xs font-medium text-[var(--danger)] transition hover:bg-red-500/10 disabled:opacity-40"
              >
                <XCircle className="h-3.5 w-3.5" />
                Reject
              </button>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={isBusy}
                  onClick={() =>
                    void onResume({
                      action: "save_only",
                      text: editorText,
                    })
                  }
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2 text-xs font-medium text-[var(--text)] transition hover:border-[var(--accent)] hover:text-[var(--accent)] disabled:opacity-40"
                >
                  <Check className="h-3.5 w-3.5" />
                  Save as approved
                </button>

                <button
                  type="button"
                  disabled={isBusy || editorText.length > 3000}
                  onClick={() => setConfirmOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-4 py-2 text-xs font-medium text-[var(--accent-foreground)] transition hover:bg-[var(--accent-hover)] disabled:opacity-40"
                >
                  <Send className="h-3.5 w-3.5 text-[var(--gold)]" />
                  Approve & Publish
                </button>
              </div>
            </div>
          </div>
        )}
        {!isPending && status === "approved" && activePostId && onPublishSavedPost && (
          <div className="flex shrink-0 items-center justify-between gap-2 border-t border-[var(--border)] bg-[var(--bg)] p-4">
            <span className="text-xs text-[var(--text-muted)]">
              Approved draft ready to post to LinkedIn.
            </span>
            <button
              type="button"
              disabled={isBusy || isSavingInline || editorText.length > 3000}
              onClick={() => setConfirmOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-4 py-2 text-xs font-medium text-[var(--accent-foreground)] transition hover:bg-[var(--accent-hover)] disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5 text-[var(--gold)]" />
              Publish to LinkedIn
            </button>
          </div>
        )}
      </aside>

      <PublishConfirmDialog
        open={confirmOpen}
        dryRun={dryRun}
        finalText={editorText}
        images={images}
        isSubmitting={isBusy || isSavingInline}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={async () => {
          setConfirmOpen(false);
          if (isPending) {
            await onResume({
              action: "approve",
              text: editorText,
              confirm_publish: true,
            });
          } else if (activePostId && onPublishSavedPost) {
            if (isDirty) {
              await handleSave();
            }
            await onPublishSavedPost(activePostId);
          }
        }}
      />
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import {
  Check,
  ExternalLink,
  RefreshCw,
  Search,
  Send,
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
  onUploadPostImages: (postId: number, files: File[]) => Promise<void>;
  onReorderImages: (postId: number, imageIds: number[]) => Promise<void>;
  onUpdateImageAltText: (imageId: number, altText: string) => Promise<void>;
  onDeleteImage: (imageId: number) => Promise<void>;
  onResume: (decision: ResumeDecisionInput) => Promise<void>;
}

type DrawerTab = "review" | "images" | "sources" | "history";

export function ReviewDrawer({
  open,
  post,
  pendingInterrupt,
  dryRun,
  isBusy,
  isUploadingImage,
  onClose,
  onSaveEdit,
  onUploadPostImages,
  onReorderImages,
  onUpdateImageAltText,
  onDeleteImage,
  onResume,
}: ReviewDrawerProps) {
  const [tab, setTab] = useState<DrawerTab>("review");
  const [editorText, setEditorText] = useState("");
  const [savedBaseline, setSavedBaseline] = useState("");
  const [feedback, setFeedback] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);

  const latestDraftText =
    pendingInterrupt?.draft ??
    post?.final_text ??
    post?.drafts?.[post.drafts.length - 1]?.text ??
    "";

  const activePostId = pendingInterrupt?.post_id ?? post?.id ?? null;
  const isPending = Boolean(
    pendingInterrupt && (!post || !pendingInterrupt.post_id || pendingInterrupt.post_id === post.id)
  );

  useEffect(() => {
    setEditorText(latestDraftText);
    setSavedBaseline(latestDraftText);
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

  const sources = pendingInterrupt?.sources ?? post?.sources ?? [];
  const drafts = post?.drafts ?? [];
  const images = post?.images ?? [];
  const versionNumber =
    pendingInterrupt?.draft_version ??
    drafts[drafts.length - 1]?.version ??
    1;
  const status = post?.status ?? (isPending ? "in_review" : "drafting");
  const isDirty = editorText !== savedBaseline;

  const handleSave = async () => {
    if (!activePostId || !isDirty) return;
    await onSaveEdit(activePostId, editorText);
    setSavedBaseline(editorText);
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/50 backdrop-blur-xs">
      <div className="fixed inset-0" onClick={onClose} />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Draft review drawer"
        className="relative z-10 flex h-full w-full max-w-2xl flex-col border-l border-[var(--border)] bg-[var(--surface)] shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-[var(--border)] px-5 py-4">
          <div className="flex flex-wrap items-center gap-2">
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

        <div className="flex border-b border-[var(--border)] px-5">
          {(
            [
              { id: "review", label: "Editor & Preview" },
              { id: "images", label: `Images (${images.length})` },
              { id: "sources", label: `Sources (${sources.length})` },
              { id: "history", label: `History (${drafts.length})` },
            ] as const
          ).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={cn(
                "border-b-2 px-3 py-2.5 text-xs font-medium transition",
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
          {tab === "review" && (
            <>
              <CritiquePanel critique={pendingInterrupt?.critique} />
              <DraftEditor
                text={editorText}
                isDirty={isDirty}
                isSaving={isBusy}
                readOnly={!activePostId}
                onChange={setEditorText}
                onSaveEdit={() => void handleSave()}
              />
              <div className="space-y-2">
                <div className="text-xs font-medium text-[var(--text-muted)]">
                  LinkedIn feed preview
                </div>
                <LinkedInPreview text={editorText} images={images} />
              </div>

              {post?.linkedin_url && (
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

          {tab === "history" && (
            <VersionHistory
              drafts={drafts}
              currentEditorText={editorText}
              onRestore={(restoredText) => {
                setEditorText(restoredText);
                setTab("review");
              }}
            />
          )}
        </div>

        {isPending && (
          <div className="space-y-3 border-t border-[var(--border)] bg-[var(--bg)] p-4">
            <div className="flex gap-2">
              <input
                type="text"
                value={feedback}
                onChange={(e) => setFeedback(e.target.value)}
                placeholder="Feedback to regenerate (e.g. make it shorter, add a code example)..."
                className="flex-1 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-xs outline-none focus:border-[var(--accent)]"
              />
              <button
                type="button"
                disabled={isBusy || !feedback.trim()}
                onClick={async () => {
                  const fb = feedback.trim();
                  setFeedback("");
                  await onResume({
                    action: "regenerate",
                    feedback: fb,
                    text: editorText,
                  });
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-xs font-medium text-[var(--text)] transition hover:border-[var(--gold-border)] hover:text-[var(--gold)] disabled:opacity-40"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Regenerate
              </button>
              <button
                type="button"
                disabled={isBusy}
                onClick={async () => {
                  const fb = feedback.trim();
                  setFeedback("");
                  await onResume({
                    action: "re_research",
                    feedback: fb || undefined,
                  });
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-xs font-medium text-[var(--text)] transition hover:border-[var(--accent)] hover:text-[var(--accent)] disabled:opacity-40"
              >
                <Search className="h-3.5 w-3.5" />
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
      </aside>

      <PublishConfirmDialog
        open={confirmOpen}
        dryRun={dryRun}
        finalText={editorText}
        images={images}
        isSubmitting={isBusy}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={async () => {
          setConfirmOpen(false);
          await onResume({
            action: "approve",
            text: editorText,
            confirm_publish: true,
          });
        }}
      />
    </div>
  );
}

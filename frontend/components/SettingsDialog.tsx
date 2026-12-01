"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, Settings2, X, XCircle } from "lucide-react";
import { toast } from "sonner";

import { LinkedInConnectCard } from "@/components/LinkedInConnectCard";
import { exportApi, settingsApi } from "@/lib/api";

interface SettingsDialogProps {
  open: boolean;
  onClose: () => void;
}

export function SettingsDialog({ open, onClose }: SettingsDialogProps) {
  const queryClient = useQueryClient();
  const { data: settings, isLoading } = useQuery({
    queryKey: ["settings"],
    queryFn: () => settingsApi.get(),
    enabled: open,
  });

  const [dryRun, setDryRun] = useState(true);
  const [llmModel, setLlmModel] = useState("");
  const [defaultTone, setDefaultTone] = useState("");
  const [defaultStyleGuide, setDefaultStyleGuide] = useState("");
  const [defaultHashtags, setDefaultHashtags] = useState("");
  const [emojiPolicy, setEmojiPolicy] = useState("none");
  const [seriesMarkerFormat, setSeriesMarkerFormat] = useState("Day {day}/{total}");

  useEffect(() => {
    if (!settings) return;
    setDryRun(settings.dry_run);
    setLlmModel(settings.llm_model);
    setDefaultTone(settings.default_tone);
    setDefaultStyleGuide(settings.default_style_guide);
    setDefaultHashtags(settings.default_hashtags);
    setEmojiPolicy(settings.emoji_policy);
    setSeriesMarkerFormat(settings.series_marker_format);
  }, [settings]);

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  const mutation = useMutation({
    mutationFn: settingsApi.update,
    onSuccess: (updated) => {
      queryClient.setQueryData(["settings"], updated);
      toast.success("Settings saved");
      onClose();
    },
    onError: (err: Error) => {
      toast.error(err.message);
    },
  });

  if (!open) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    mutation.mutate({
      dry_run: dryRun,
      llm_model: llmModel,
      default_tone: defaultTone,
      default_style_guide: defaultStyleGuide,
      default_hashtags: defaultHashtags,
      emoji_policy: emojiPolicy,
      series_marker_format: seriesMarkerFormat,
    });
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="settings-title"
        className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-5 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Settings2 className="h-5 w-5 text-[var(--accent)]" />
            <h2 id="settings-title" className="text-lg font-semibold">
              Global Settings
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings"
            className="rounded-lg p-1.5 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {isLoading || !settings ? (
          <div className="py-10 text-center text-sm text-[var(--text-muted)]">
            Loading settings...
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-1 gap-2 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3 sm:grid-cols-3">
              <div className="flex items-center gap-2 text-xs">
                {settings.groq_configured ? (
                  <CheckCircle2 className="h-4 w-4 text-[var(--success)]" />
                ) : (
                  <XCircle className="h-4 w-4 text-[var(--gold)]" />
                )}
                <span>Groq key {settings.groq_configured ? "set" : "missing"}</span>
              </div>
              <div className="flex items-center gap-2 text-xs">
                {settings.tavily_configured ? (
                  <CheckCircle2 className="h-4 w-4 text-[var(--success)]" />
                ) : (
                  <XCircle className="h-4 w-4 text-[var(--gold)]" />
                )}
                <span>Tavily key {settings.tavily_configured ? "set" : "missing"}</span>
              </div>
              <div className="flex items-center gap-2 text-xs">
                {settings.linkedin_configured ? (
                  <CheckCircle2 className="h-4 w-4 text-[var(--success)]" />
                ) : (
                  <XCircle className="h-4 w-4 text-[var(--danger)]" />
                )}
                <span>
                  LinkedIn {settings.linkedin_configured ? "connected" : "disconnected"}
                </span>
              </div>
            </div>

            <LinkedInConnectCard />

            <label className="flex items-center justify-between rounded-xl border border-[var(--border)] bg-[var(--bg)] px-4 py-3">
              <div>
                <div className="text-sm font-medium">Dry-run mode</div>
                <div className="text-xs text-[var(--text-muted)]">
                  Simulate publishing and return a mock URN without posting to LinkedIn.
                </div>
              </div>
              <input
                type="checkbox"
                checked={dryRun}
                onChange={(e) => setDryRun(e.target.checked)}
                className="h-4 w-4 accent-[var(--accent)]"
              />
            </label>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs text-[var(--text-muted)]">
                  Writing model ({settings.llm_provider})
                </label>
                <input
                  type="text"
                  value={llmModel}
                  onChange={(e) => setLlmModel(e.target.value)}
                  className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-[var(--text-muted)]">
                  Emoji policy
                </label>
                <select
                  value={emojiPolicy}
                  onChange={(e) => setEmojiPolicy(e.target.value)}
                  className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
                >
                  <option value="none">No emojis (default)</option>
                  <option value="0-3">Allow 0-3 emojis</option>
                </select>
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs text-[var(--text-muted)]">
                Default tone
              </label>
              <input
                type="text"
                value={defaultTone}
                onChange={(e) => setDefaultTone(e.target.value)}
                className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs text-[var(--text-muted)]">
                Default style guide
              </label>
              <textarea
                rows={3}
                value={defaultStyleGuide}
                onChange={(e) => setDefaultStyleGuide(e.target.value)}
                className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
              />
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs text-[var(--text-muted)]">
                  Default hashtags rule
                </label>
                <input
                  type="text"
                  value={defaultHashtags}
                  onChange={(e) => setDefaultHashtags(e.target.value)}
                  className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-[var(--text-muted)]">
                  Series marker format
                </label>
                <input
                  type="text"
                  value={seriesMarkerFormat}
                  onChange={(e) => setSeriesMarkerFormat(e.target.value)}
                  className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border)] bg-[var(--bg)] px-4 py-3 text-xs">
              <span className="font-medium text-[var(--text)]">Export all threads</span>
              <div className="flex items-center gap-2">
                <a
                  href={exportApi.allUrl("md")}
                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 hover:border-[var(--gold-border)] hover:text-[var(--gold)]"
                >
                  <Download className="h-3 w-3" />
                  Markdown
                </a>
                <a
                  href={exportApi.allUrl("json")}
                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 hover:border-[var(--gold-border)] hover:text-[var(--gold)]"
                >
                  <Download className="h-3 w-3" />
                  JSON
                </a>
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-xl border border-[var(--border)] px-4 py-2 text-sm text-[var(--text-muted)] hover:bg-[var(--surface-hover)]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={mutation.isPending}
                className="rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-4 py-2 text-sm font-medium text-[var(--accent-foreground)] hover:bg-[var(--accent-hover)] disabled:opacity-50"
              >
                {mutation.isPending ? "Saving..." : "Save settings"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}

"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Link2, LogOut, RefreshCw, AlertTriangle } from "lucide-react";
import { toast } from "sonner";

import { linkedinApi } from "@/lib/api";

export function LinkedInConnectCard() {
  const queryClient = useQueryClient();
  const { data: status, isLoading } = useQuery({
    queryKey: ["linkedin-status"],
    queryFn: () => linkedinApi.status(),
  });

  const disconnectMutation = useMutation({
    mutationFn: () => linkedinApi.disconnect(),
    onSuccess: (next) => {
      queryClient.setQueryData(["linkedin-status"], next);
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
      toast.success("LinkedIn disconnected");
    },
    onError: (err: Error) => toast.error(err.message),
  });

  if (isLoading) {
    return (
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3.5 text-xs text-[var(--text-muted)]">
        Checking LinkedIn connection...
      </div>
    );
  }

  const connected = Boolean(status?.connected);
  const expiringSoon = Boolean(status?.expiring_soon);

  return (
    <div className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {connected ? (
            expiringSoon ? (
              <AlertTriangle className="h-4 w-4 text-[var(--gold)]" />
            ) : (
              <CheckCircle2 className="h-4 w-4 text-[var(--success)]" />
            )
          ) : (
            <Link2 className="h-4 w-4 text-[var(--danger)]" />
          )}
          <div>
            <div className="text-sm font-medium">
              {connected
                ? `Connected as ${status?.name || "LinkedIn Member"}`
                : "LinkedIn disconnected"}
            </div>
            <div className="text-[11px] text-[var(--text-muted)]">
              {connected
                ? status?.days_until_expiry !== null && status?.days_until_expiry !== undefined
                  ? `Token expires in ${status.days_until_expiry} days`
                  : "OAuth 2.0 token active"
                : "Connect your personal LinkedIn profile to publish approved posts."}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <a
            href={linkedinApi.loginUrl()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--gold-border)] bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-[var(--accent-foreground)] transition hover:bg-[var(--accent-hover)]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            {connected ? "Reconnect" : "Connect LinkedIn"}
          </a>
          {connected && (
            <button
              type="button"
              disabled={disconnectMutation.isPending}
              onClick={() => disconnectMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border)] px-3 py-1.5 text-xs text-[var(--danger)] hover:bg-red-500/10 disabled:opacity-50"
            >
              <LogOut className="h-3.5 w-3.5" />
              Disconnect
            </button>
          )}
        </div>
      </div>

      {connected && expiringSoon && (
        <p className="text-[11px] text-[var(--gold)]">
          Your LinkedIn access token expires in under 7 days. Click Reconnect to renew it.
        </p>
      )}
    </div>
  );
}

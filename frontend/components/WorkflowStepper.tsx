"use client";

import { CheckCircle2, Circle, Loader2 } from "lucide-react";

import { cn } from "@/lib/utils";

interface WorkflowStepperProps {
  activeNode: string | null;
  completedNodes: string[];
}

const STEPS = [
  { id: "route_intent", label: "Routing" },
  { id: "research", label: "Researching" },
  { id: "draft", label: "Drafting" },
  { id: "critique", label: "Checking" },
  { id: "human_review", label: "Awaiting review" },
];

export function WorkflowStepper({ activeNode, completedNodes }: WorkflowStepperProps) {
  if (!activeNode && completedNodes.length === 0) return null;

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[var(--gold-border)] bg-[var(--surface)] px-3 py-2 text-xs">
      {STEPS.map((step, index) => {
        const isCurrent = activeNode === step.id;
        const isDone = completedNodes.includes(step.id) && !isCurrent;

        return (
          <div key={step.id} className="flex items-center gap-1.5">
            {isCurrent ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--gold)]" />
            ) : isDone ? (
              <CheckCircle2 className="h-3.5 w-3.5 text-[var(--accent)]" />
            ) : (
              <Circle className="h-3.5 w-3.5 text-[var(--text-muted)]/50" />
            )}
            <span
              className={cn(
                "font-medium",
                isCurrent
                  ? "text-[var(--gold)]"
                  : isDone
                    ? "text-[var(--text)]"
                    : "text-[var(--text-muted)]"
              )}
            >
              {step.label}
            </span>
            {index < STEPS.length - 1 && (
              <span className="ml-1 text-[var(--border)]">/</span>
            )}
          </div>
        );
      })}
    </div>
  );
}

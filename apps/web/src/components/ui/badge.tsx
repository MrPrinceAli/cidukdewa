import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider",
  {
    variants: {
      variant: {
        neutral: "border-foreground/25 bg-foreground/5 text-foreground",
        info: "border-blue-400/30 bg-blue-500/10 text-blue-300",
        cyan: "border-teal-400/30 bg-teal-500/10 text-teal-300",
        green: "border-green-400/30 bg-green-500/10 text-green-300",
        amber: "border-amber-400/30 bg-amber-500/10 text-amber-300",
        red: "border-red-400/30 bg-red-500/10 text-red-300",
      },
    },
    defaultVariants: { variant: "neutral" },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

const STATUS_COLORS: Record<string, BadgeProps["variant"]> = {
  DISCOVERED: "neutral",
  QUEUED_FOR_INSPECTION: "info",
  INSPECTED: "cyan",
  AI_ANALYZED: "cyan",
  NEEDS_REVIEW: "amber",
  HUMAN_APPROVED: "green",
  READY_TO_SUBMIT: "green",
  SUBMITTED: "green",
  REJECTED_BY_REVIEW: "red",
  UNREACHABLE: "red",
  UNSAFE_TO_INSPECT: "red",
  INVALID_CONTEST_URL: "red",
  INTERNAL_DUPLICATE: "amber",
  BENIGN: "neutral",
  INSUFFICIENT_EVIDENCE: "amber",
  ARCHIVED: "neutral",
};

const ORGANIZER_COLORS: Record<string, BadgeProps["variant"]> = {
  NOT_SUBMITTED: "neutral",
  PENDING: "amber",
  VALID: "green",
  REJECTED: "red",
  DUPLICATE: "amber",
  DISQUALIFIED: "red",
};

export function StatusBadge({ status }: { status: string }) {
  return <Badge variant={STATUS_COLORS[status] ?? "neutral"}>{status}</Badge>;
}

export function OrganizerBadge({ status }: { status: string | null }) {
  return (
    <Badge variant={ORGANIZER_COLORS[status ?? "NOT_SUBMITTED"] ?? "neutral"}>
      {status ?? "NOT_SUBMITTED"}
    </Badge>
  );
}

export function CategoryBadge({ category }: { category: string | null }) {
  return <Badge variant={category ? "info" : "neutral"}>{category ?? "UNCLASSIFIED"}</Badge>;
}

import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider",
  {
    variants: {
      variant: {
        neutral: "border-foreground/25 bg-background text-foreground",
        info: "border-blue-300 bg-blue-50 text-blue-700",
        cyan: "border-teal-300 bg-teal-50 text-teal-700",
        green: "border-green-300 bg-green-50 text-green-700",
        amber: "border-amber-300 bg-amber-50 text-amber-800",
        red: "border-red-300 bg-red-50 text-red-700",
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

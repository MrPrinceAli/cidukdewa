import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold",
  {
    variants: {
      variant: {
        neutral: "border-border bg-[hsl(215_40%_14%)] text-muted-foreground",
        info: "border-[hsl(217_91%_60%/0.3)] bg-[hsl(217_91%_60%/0.12)] text-[hsl(217_91%_70%)]",
        cyan: "border-[hsl(187_87%_53%/0.3)] bg-[hsl(187_87%_53%/0.12)] text-[hsl(187_87%_60%)]",
        green: "border-[hsl(161_76%_51%/0.3)] bg-[hsl(161_76%_51%/0.12)] text-[hsl(161_76%_58%)]",
        amber: "border-[hsl(45_96%_56%/0.3)] bg-[hsl(45_96%_56%/0.12)] text-[hsl(45_96%_62%)]",
        red: "border-[hsl(0_90%_71%/0.3)] bg-[hsl(0_90%_71%/0.12)] text-[hsl(0_90%_75%)]",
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

import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-md text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40 disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        default:
          "border border-border bg-card text-foreground hover:bg-[hsl(215_40%_16%)]",
        primary:
          "bg-[hsl(187_87%_53%)] text-[hsl(190_90%_8%)] hover:brightness-110",
        success:
          "border border-[hsl(161_76%_51%/0.4)] bg-[hsl(161_76%_51%/0.15)] text-[hsl(161_76%_60%)] hover:bg-[hsl(161_76%_51%/0.22)]",
        warning:
          "border border-[hsl(45_96%_56%/0.4)] bg-[hsl(45_96%_56%/0.15)] text-[hsl(45_96%_62%)] hover:bg-[hsl(45_96%_56%/0.22)]",
        danger:
          "border border-[hsl(0_90%_71%/0.4)] bg-[hsl(0_90%_71%/0.15)] text-[hsl(0_90%_75%)] hover:bg-[hsl(0_90%_71%/0.22)]",
        ghost: "hover:bg-[hsl(215_40%_16%)] text-muted-foreground",
      },
      size: {
        default: "h-9 px-4",
        sm: "h-8 px-3 text-xs",
        lg: "h-10 px-6",
        icon: "h-9 w-9",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, ...props }, ref) => (
    <button ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />
  ),
);
Button.displayName = "Button";

export { Button, buttonVariants };

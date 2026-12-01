import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-none border text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-foreground focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        default:
          "border-foreground/25 bg-transparent text-foreground hover:bg-foreground hover:text-background",
        primary:
          "border-foreground bg-foreground text-background hover:border-accent hover:bg-accent hover:text-white",
        accent:
          "border-accent bg-accent text-white hover:border-foreground hover:bg-foreground",
        success:
          "border-success/40 bg-success/10 text-success hover:bg-success hover:text-white",
        warning:
          "border-warning/40 bg-warning/10 text-warning hover:bg-warning hover:text-white",
        danger:
          "border-danger/40 bg-danger/10 text-danger hover:bg-danger hover:text-white",
        ghost:
          "border-transparent bg-transparent text-muted-foreground hover:bg-muted/10 hover:text-foreground",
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

import type { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export type BadgeVariant = "default" | "teal" | "verified" | "warning" | "error";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  default: "bg-[#F4F4F5] text-[#71717A] border-[#E4E4E7]",
  teal: "bg-[#F0FDFA] text-[#0F766E] border-[#CCFBF1]",
  verified: "bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]",
  warning: "bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]",
  error: "bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]",
};

export function Badge({ className, variant = "default", ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded-md border leading-none whitespace-nowrap",
        VARIANT_CLASSES[variant],
        className,
      )}
      {...props}
    />
  );
}

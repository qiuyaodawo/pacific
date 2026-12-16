import type { ButtonHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export type ButtonVariant = "default" | "secondary" | "outline" | "ghost" | "destructive";
export type ButtonSize = "sm" | "md" | "icon";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  default:
    "bg-accent text-on-accent border border-accent hover:bg-accent-hover hover:border-accent-hover",
  secondary:
    "bg-panel text-ink border border-border hover:bg-border/60",
  outline:
    "bg-surface text-ink border border-border hover:bg-panel",
  ghost:
    "bg-transparent text-ink border border-transparent hover:bg-panel",
  destructive:
    "bg-error-tint text-error border border-error-border hover:bg-error-border/40",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "h-7 px-2.5 text-xs rounded-md gap-1.5",
  md: "h-8 px-3 text-[13px] rounded-md gap-2",
  icon: "h-8 w-8 rounded-md justify-center",
};

export function Button({
  className,
  variant = "default",
  size = "md",
  type = "button",
  disabled,
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled}
      className={cn(
        "inline-flex items-center font-medium transition-colors cursor-pointer select-none",
        "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent",
        "disabled:opacity-50 disabled:pointer-events-none",
        VARIANT_CLASSES[variant],
        SIZE_CLASSES[size],
        className,
      )}
      {...props}
    />
  );
}

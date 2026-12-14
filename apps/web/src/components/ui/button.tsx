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
    "bg-[#0F766E] text-white border border-[#0F766E] hover:bg-[#115E59] hover:border-[#115E59]",
  secondary:
    "bg-[#F4F4F5] text-[#18181B] border border-[#E4E4E7] hover:bg-[#E4E4E7]/60",
  outline:
    "bg-[#FFFFFF] text-[#18181B] border border-[#E4E4E7] hover:bg-[#F4F4F5]",
  ghost:
    "bg-transparent text-[#18181B] border border-transparent hover:bg-[#F4F4F5]",
  destructive:
    "bg-[#FEF2F2] text-[#B91C1C] border border-[#FECACA] hover:bg-[#FEE2E2]",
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
        "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[#0F766E]",
        "disabled:opacity-50 disabled:pointer-events-none",
        VARIANT_CLASSES[variant],
        SIZE_CLASSES[size],
        className,
      )}
      {...props}
    />
  );
}

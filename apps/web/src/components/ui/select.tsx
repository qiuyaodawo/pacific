import type { SelectHTMLAttributes } from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  wrapperClassName?: string;
}

export function Select({ className, wrapperClassName, children, ...props }: SelectProps) {
  return (
    <div className={cn("relative inline-flex items-center", wrapperClassName)}>
      <select
        className={cn(
          "appearance-none h-8 pl-2.5 pr-7 text-[13px] bg-surface text-ink border border-border rounded-md",
          "hover:border-border focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent",
          "disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer",
          className,
        )}
        {...props}
      >
        {children}
      </select>
      <ChevronDown className="w-3.5 h-3.5 text-muted pointer-events-none absolute right-2" />
    </div>
  );
}

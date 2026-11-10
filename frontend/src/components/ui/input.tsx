import * as React from "react";
import { cn } from "@/lib/utils";

type InputProps = React.InputHTMLAttributes<HTMLInputElement>;

const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ className, type, "aria-invalid": ariaInvalid, ...props }, ref) => {
    return (
      <input
        type={type}
        aria-invalid={ariaInvalid}
        className={cn(
          "flex h-11 min-h-11 w-full rounded-md border border-border-strong bg-surface-2 px-3 py-2 text-sm text-foreground transition-colors file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)] disabled:cursor-not-allowed disabled:opacity-50",
          ariaInvalid === true || ariaInvalid === "true"
            ? "border-sev-critical focus-visible:outline-[var(--sev-critical)]"
            : null,
          className,
        )}
        {...props}
        ref={ref}
      />
    );
  },
);
Input.displayName = "Input";

export { Input };

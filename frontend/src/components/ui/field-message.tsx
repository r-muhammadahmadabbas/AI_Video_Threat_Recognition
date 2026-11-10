import { cn } from "@/lib/utils";

/** Inline field-level hint or error (keep near the control). */
export function FieldMessage({
  id,
  children,
  tone = "muted",
  className,
}: {
  id?: string;
  children: React.ReactNode;
  tone?: "muted" | "error";
  className?: string;
}) {
  if (!children) return null;
  return (
    <p
      id={id}
      role={tone === "error" ? "alert" : undefined}
      className={cn(
        "text-xs",
        tone === "error" ? "text-sev-critical" : "text-muted-foreground",
        className,
      )}
    >
      {children}
    </p>
  );
}

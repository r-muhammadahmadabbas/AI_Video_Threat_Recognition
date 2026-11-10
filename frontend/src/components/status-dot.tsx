import { cn } from "@/lib/utils";

export function StatusDot({
  online,
  label,
  className,
}: {
  online: boolean;
  /** Accessible name when the adjacent text is not enough (color-not-only). */
  label?: string;
  className?: string;
}) {
  const resolved = label ?? (online ? "Online" : "Offline");
  return (
    <span
      className={cn("relative flex h-2.5 w-2.5 shrink-0", className)}
      role="img"
      aria-label={resolved}
    >
      <span
        className={cn(
          "relative inline-flex h-2.5 w-2.5 rounded-full",
          online ? "bg-ok" : "bg-muted-foreground",
        )}
        aria-hidden="true"
      />
    </span>
  );
}

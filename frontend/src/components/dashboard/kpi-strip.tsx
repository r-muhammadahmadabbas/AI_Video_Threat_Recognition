"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { cn } from "@/lib/utils";

/** Compact secondary metric — not a same-size hero card. */
export function KpiStat({
  label,
  value,
  href,
  tone = "default",
  hint,
}: {
  label: string;
  value: ReactNode;
  href?: string;
  tone?: "default" | "critical" | "ok" | "warning";
  hint?: string;
}) {
  const toneClass =
    tone === "critical"
      ? "text-sev-critical"
      : tone === "ok"
        ? "text-ok"
        : tone === "warning"
          ? "text-sev-high"
          : "text-foreground";

  const body = (
    <div
      className={cn(
        "flex min-h-14 flex-col justify-center gap-0.5 rounded-lg border border-border bg-surface-1 px-3 py-2.5",
        href &&
          "transition-colors hover:border-border-strong hover:bg-surface-2/60",
      )}
    >
      <p className="text-xs text-muted-foreground">{label}</p>
      <p
        className={cn("font-mono text-lg tabular-nums leading-none", toneClass)}
      >
        {value}
      </p>
      {hint ? <p className="text-[11px] text-muted-foreground">{hint}</p> : null}
    </div>
  );

  if (href) {
    return (
      <Link href={href} className="block rounded-lg">
        {body}
      </Link>
    );
  }
  return body;
}

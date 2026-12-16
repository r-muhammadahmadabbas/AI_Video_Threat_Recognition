"use client";

import { useMemo, useState } from "react";
import { Activity, Crosshair, Film, ShieldAlert, Timer } from "lucide-react";
import { DetectionResponse } from "@/types";
import { classInfo, ruleLabel } from "@/lib/labels";
import { Badge } from "@/components/ui/badge";
import { SeverityBadge } from "@/components/status-badges";
import { MediaOverlay } from "./MediaOverlay";
import { DetectionTimeline } from "./DetectionTimeline";
import { cn } from "@/lib/utils";

interface AnalysisReportProps {
  result: DetectionResponse;
  mediaUrl?: string;
  mediaType?: "video" | "image";
}

export function AnalysisReport({
  result,
  mediaUrl,
  mediaType = "video",
}: AnalysisReportProps) {
  const [selected, setSelected] = useState<number | null>(null);

  const threats = result.detections.filter((d) => d.is_threat);
  // One row per second (keep strongest hit) — raw frame dumps spam the list
  // when flip-TTA or multi-frame sampling repeats the same gun.
  const weaponThreats = useMemo(() => {
    const bestBySecond = new Map<
      string,
      (typeof result.detections)[number]
    >();
    for (const detection of result.detections) {
      const isWeapon =
        detection.weapon ||
        classInfo(detection.class_name).category === "Weapon";
      if (!isWeapon) continue;
      const second = detection.timestamp.toFixed(1);
      const key = `${detection.class_name}|${second}`;
      const existing = bestBySecond.get(key);
      if (!existing || detection.confidence > existing.confidence) {
        bestBySecond.set(key, detection);
      }
    }
    return [...bestBySecond.values()].sort(
      (a, b) => a.timestamp - b.timestamp,
    );
  }, [result.detections]);

  const findings = useMemo(() => {
    const map = new Map<
      string,
      {
        class_name: string;
        count: number;
        maxConfidence: number;
        first: number;
        last: number;
        threat: boolean;
      }
    >();
    for (const detection of result.detections) {
      const info = classInfo(detection.class_name);
      const existing = map.get(detection.class_name);
      if (existing) {
        existing.count += 1;
        existing.maxConfidence = Math.max(
          existing.maxConfidence,
          detection.confidence,
        );
        existing.first = Math.min(existing.first, detection.timestamp);
        existing.last = Math.max(existing.last, detection.timestamp);
      } else {
        map.set(detection.class_name, {
          class_name: detection.class_name,
          count: 1,
          maxConfidence: detection.confidence,
          first: detection.timestamp,
          last: detection.timestamp,
          threat: info.threat || detection.is_threat,
        });
      }
    }
    return [...map.values()].sort((a, b) => {
      if (a.threat !== b.threat) return a.threat ? -1 : 1;
      return b.maxConfidence - a.maxConfidence;
    });
  }, [result.detections]);

  const stats = [
    {
      label: "Frames analyzed",
      value: result.total_frames,
      icon: Film,
      accent: "text-muted-foreground",
    },
    {
      label: "Objects detected",
      value: result.detections.length,
      icon: Crosshair,
      accent: "text-sev-low",
    },
    {
      label: "Threats",
      value: threats.length,
      icon: ShieldAlert,
      accent: threats.length ? "text-sev-critical" : "text-muted-foreground",
    },
    {
      label: "Rule events",
      value: result.events.length,
      icon: Activity,
      accent: result.events.length ? "text-sev-high" : "text-muted-foreground",
    },
  ];

  return (
    <div className="analysis-reveal flex flex-col gap-6">
      {mediaUrl && (
        <MediaOverlay
          src={mediaUrl}
          mediaType={mediaType}
          detections={result.detections}
          events={result.events}
        />
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {stats.map((stat) => (
          <div
            key={stat.label}
            className="flex items-center gap-3 rounded-lg border border-border bg-surface-1 p-4"
          >
            <stat.icon
              className={cn("h-5 w-5 shrink-0", stat.accent)}
              aria-hidden="true"
            />
            <div>
              <div className="text-xl font-semibold leading-none tabular-nums">
                {stat.value}
              </div>
              <div className="mt-1 text-xs text-muted-foreground">
                {stat.label}
              </div>
            </div>
          </div>
        ))}
      </div>

      {weaponThreats.length > 0 && (
        <div className="rounded-lg border border-sev-critical/40 bg-sev-critical-bg p-4">
          <div className="flex items-center gap-2 font-semibold text-sev-critical">
            <ShieldAlert className="h-5 w-5" aria-hidden="true" />
            Weapon identified
          </div>
          <ul className="mt-2 space-y-1 text-sm text-sev-critical">
            {weaponThreats.map((detection, index) => {
              const info = classInfo(detection.class_name);
              return (
                <li key={`${detection.timestamp}-${index}`}>
                  <span className="font-medium">{info.label}</span> detected at{" "}
                  <span className="font-mono tabular-nums">
                    t={detection.timestamp.toFixed(1)}s
                  </span>{" "}
                  (confidence {(detection.confidence * 100).toFixed(1)}%)
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {result.detections.length > 0 && (
        <div className="rounded-lg border border-border bg-surface-1 p-4">
          <div className="mb-1 flex items-center gap-2 text-sm font-semibold">
            <Timer
              className="h-4 w-4 text-muted-foreground"
              aria-hidden="true"
            />
            Detection timeline
          </div>
          <DetectionTimeline
            result={result}
            selected={selected}
            onSelect={setSelected}
          />
        </div>
      )}

      {findings.length > 0 && (
        <div className="rounded-lg border border-border bg-surface-1">
          <div className="border-b border-border px-4 py-3 text-sm font-semibold">
            Findings summary
          </div>
          <ul className="divide-y divide-border">
            {findings.map((finding) => {
              const info = classInfo(finding.class_name);
              const FindingIcon = info.icon;
              return (
                <li
                  key={finding.class_name}
                  className="flex flex-wrap items-center justify-between gap-2 px-4 py-3"
                >
                  <div className="flex items-center gap-3">
                    <FindingIcon
                      className={cn(
                        "h-5 w-5 shrink-0",
                        info.threat ? "text-sev-high" : "text-muted-foreground",
                      )}
                      aria-hidden="true"
                    />
                    <Badge variant={info.threat ? "destructive" : "secondary"}>
                      {info.category}
                    </Badge>
                    <div>
                      <div className="text-sm font-medium">{info.label}</div>
                      <div className="text-xs text-muted-foreground">
                        {finding.count} observation
                        {finding.count > 1 ? "s" : ""} between{" "}
                        {finding.first.toFixed(1)}s and{" "}
                        {finding.last.toFixed(1)}s
                      </div>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-sm font-semibold">
                      {(finding.maxConfidence * 100).toFixed(1)}%
                    </div>
                    <div className="text-xs text-muted-foreground">
                      max confidence
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {result.events.length > 0 && (
        <div className="rounded-lg border border-border bg-surface-1">
          <div className="border-b border-border px-4 py-3 text-sm font-semibold">
            Rule triggers
          </div>
          <ul className="divide-y divide-border">
            {result.events.map((event, index) => (
              <li
                key={`${event.rule}-${event.timestamp}-${index}`}
                className="flex flex-wrap items-center justify-between gap-2 px-4 py-3"
              >
                <div className="flex items-center gap-3">
                  <SeverityBadge severity={event.severity} />
                  <div>
                    <div className="text-sm font-medium">
                      {ruleLabel(event.rule)}
                    </div>
                    <div className="text-xs text-muted-foreground">
                      at {event.timestamp.toFixed(1)}s · tracks{" "}
                      {event.tracker_ids.join(", ") || "n/a"}
                    </div>
                  </div>
                </div>
                {Object.keys(event.details).length > 0 && (
                  <span className="font-mono text-[11px] text-muted-foreground">
                    {JSON.stringify(event.details).slice(0, 80)}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

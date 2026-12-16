"use client";

import { Suspense, useEffect, useMemo, useRef } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Eye,
  Search,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { IncidentListResponse } from "@/types";
import { useFetch } from "@/hooks/use-fetch";
import { SeverityBadge, StatusBadge } from "@/components/status-badges";
import {
  EmptyState,
  ErrorState,
  LoadingBlock,
} from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { classInfo, eventInfo, ruleLabel, severityInfo } from "@/lib/labels";
import { timeAgo } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
} from "@/components/ui/table";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const SEVERITIES = ["critical", "high", "medium", "low"];
const STATUSES = [
  "detected",
  "pending_review",
  "verified",
  "dismissed",
  "merged",
];

const PAGE_SIZE = 20;

function IncidentsContent() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const searchRef = useRef<HTMLInputElement>(null);

  const rawPage = Number(searchParams.get("page") ?? "1");
  const page =
    Number.isFinite(rawPage) && rawPage >= 1 ? Math.floor(rawPage) : 1;
  const search = searchParams.get("q") ?? "";
  const rawSeverity = searchParams.get("severity") ?? "";
  const severity = SEVERITIES.includes(rawSeverity) ? rawSeverity : "";
  const rawStatus = searchParams.get("status") ?? "";
  const status = STATUSES.includes(rawStatus) ? rawStatus : "";

  const updateParams = (updates: Record<string, string | null>) => {
    const next = new URLSearchParams(searchParams.toString());
    for (const [key, value] of Object.entries(updates)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    next.delete("page");
    const query = next.toString();
    router.replace(query ? `${pathname}?${query}` : pathname, {
      scroll: false,
    });
  };

  const goToPage = (nextPage: number) => {
    const next = new URLSearchParams(searchParams.toString());
    if (nextPage <= 1) next.delete("page");
    else next.set("page", String(nextPage));
    const query = next.toString();
    router.replace(query ? `${pathname}?${query}` : pathname, {
      scroll: false,
    });
  };

  const { data, loading, error, refetch } = useFetch<IncidentListResponse>(
    () =>
      api.getIncidents({
        page,
        page_size: PAGE_SIZE,
        event_type: search || undefined,
        severity: severity || undefined,
        status: status || undefined,
      }),
    [page, search, severity, status],
  );

  useEffect(() => {
    const interval = setInterval(refetch, 5000);
    return () => clearInterval(interval);
  }, [refetch]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey) {
        return;
      }
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable)
      ) {
        return;
      }
      event.preventDefault();
      searchRef.current?.focus();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const totalPages = useMemo(
    () => (data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1),
    [data],
  );

  const hasFilters = severity !== "" || status !== "" || search !== "";

  const openIncident = (id: number) => {
    router.push(`/incidents/${id}`);
  };

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Incidents"
        description="Review and manage security incidents · press / to filter"
        actions={
          hasFilters ? (
            <Button
              variant="ghost"
              size="sm"
              className="gap-1.5 text-muted-foreground"
              onClick={() => router.replace(pathname, { scroll: false })}
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
              Clear filters
            </Button>
          ) : null
        }
      />

      <Card>
        <CardContent className="flex flex-col gap-4 p-4 md:p-5">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative w-full sm:w-64">
              <Search
                className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
                aria-hidden="true"
              />
              <Input
                ref={searchRef}
                id="incident-filter-q"
                placeholder="Filter by event type…"
                aria-label="Filter by event type"
                value={search}
                onChange={(event) =>
                  updateParams({ q: event.target.value || null })
                }
                className="pl-8"
              />
            </div>
            <Select
              value={status || "all"}
              onValueChange={(value) =>
                updateParams({ status: value === "all" ? null : value })
              }
            >
              <SelectTrigger
                className="h-11 w-full sm:w-44"
                aria-label="Filter by status"
              >
                <SelectValue placeholder="All statuses" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All statuses</SelectItem>
                {STATUSES.map((item) => (
                  <SelectItem key={item} value={item}>
                    {item.replace(/_/g, " ")}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <div
              className="flex flex-wrap items-center gap-1.5"
              role="group"
              aria-label="Filter by severity"
            >
              <button
                type="button"
                aria-pressed={severity === ""}
                onClick={() => updateParams({ severity: null })}
                className={cn(
                  "min-h-9 cursor-pointer rounded-full border px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  severity === ""
                    ? "border-primary/50 bg-primary/15 text-primary"
                    : "border-border-strong bg-surface-2 text-muted-foreground hover:text-foreground",
                )}
              >
                All
              </button>
              {SEVERITIES.map((item) => (
                <button
                  key={item}
                  type="button"
                  aria-pressed={severity === item}
                  onClick={() => updateParams({ severity: item })}
                  className={cn(
                    "min-h-9 cursor-pointer rounded-full border px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    severity === item
                      ? "border-primary/50 bg-primary/15 text-primary"
                      : "border-border-strong bg-surface-2 text-muted-foreground hover:text-foreground",
                  )}
                >
                  {severityInfo(item).label}
                </button>
              ))}
            </div>
          </div>

          {error ? <ErrorState message={error} onRetry={refetch} /> : null}

          {loading && !data ? (
            <LoadingBlock rows={6} />
          ) : !data || data.items.length === 0 ? (
            <EmptyState
              title={hasFilters ? "No matching incidents" : "No incidents found"}
              description={
                hasFilters
                  ? "Try clearing filters or widening the search."
                  : "Detected threats appear here for operator review."
              }
              icon={AlertTriangle}
              action={
                hasFilters ? (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => router.replace(pathname, { scroll: false })}
                  >
                    Clear filters
                  </Button>
                ) : null
              }
            />
          ) : (
            <div className="max-h-[65vh] overflow-auto rounded-lg border border-border">
              <Table>
                <TableHeader className="sticky top-0 z-10 bg-surface-1">
                  <TableRow>
                    <TableHeaderCell>Time</TableHeaderCell>
                    <TableHeaderCell>Event</TableHeaderCell>
                    <TableHeaderCell>Severity</TableHeaderCell>
                    <TableHeaderCell>Status</TableHeaderCell>
                    <TableHeaderCell>Confidence</TableHeaderCell>
                    <TableHeaderCell>Camera</TableHeaderCell>
                    <TableHeaderCell className="text-right">
                      Actions
                    </TableHeaderCell>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.items.map((incident) => {
                    const EventIcon = eventInfo(incident.event_type).icon;
                    const threat = classInfo(incident.event_type).threat;
                    return (
                      <TableRow
                        key={incident.id}
                        tabIndex={0}
                        className="cursor-pointer"
                        onClick={() => openIncident(incident.id)}
                        onKeyDown={(event) => {
                          if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault();
                            openIncident(incident.id);
                          }
                        }}
                        aria-label={`Open incident ${incident.id}, ${ruleLabel(incident.event_type)}`}
                      >
                        <TableCell className="whitespace-nowrap">
                          <span
                            className="text-sm"
                            title={new Date(
                              incident.first_seen_at,
                            ).toLocaleString()}
                          >
                            {timeAgo(incident.first_seen_at)}
                          </span>
                        </TableCell>
                        <TableCell>
                          <div className="flex min-w-0 items-center gap-2.5">
                            <EventIcon
                              className={cn(
                                "h-4 w-4 shrink-0",
                                threat
                                  ? "text-sev-high"
                                  : "text-muted-foreground",
                              )}
                              aria-hidden="true"
                            />
                            <div className="min-w-0">
                              <p className="truncate text-sm font-medium">
                                {ruleLabel(incident.event_type)}
                              </p>
                              <p className="font-mono text-[11px] text-muted-foreground">
                                #{incident.id}
                              </p>
                            </div>
                          </div>
                        </TableCell>
                        <TableCell>
                          <SeverityBadge severity={incident.severity} />
                        </TableCell>
                        <TableCell>
                          <StatusBadge status={incident.status} />
                        </TableCell>
                        <TableCell>
                          <div className="flex items-center gap-2">
                            <div
                              className="h-1 w-16 overflow-hidden rounded-full bg-surface-3"
                              role="meter"
                              aria-valuemin={0}
                              aria-valuemax={100}
                              aria-valuenow={Math.round(
                                incident.confidence * 100,
                              )}
                              aria-label="Confidence"
                            >
                              <div
                                className="h-full rounded-full bg-primary"
                                style={{
                                  width: `${Math.min(100, incident.confidence * 100)}%`,
                                }}
                              />
                            </div>
                            <span className="font-mono text-xs tabular-nums">
                              {(incident.confidence * 100).toFixed(0)}%
                            </span>
                          </div>
                        </TableCell>
                        <TableCell>
                          <span className="rounded-md border border-border bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-muted-foreground">
                            Cam #{incident.camera_id}
                          </span>
                        </TableCell>
                        <TableCell className="text-right">
                          <Button
                            asChild
                            variant="outline"
                            size="sm"
                            onClick={(event) => event.stopPropagation()}
                          >
                            <Link
                              href={`/incidents/${incident.id}`}
                              aria-label={`View incident ${incident.id}`}
                            >
                              <Eye className="h-4 w-4" aria-hidden="true" />
                              View
                            </Link>
                          </Button>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-xs text-muted-foreground" aria-live="polite">
              {data && data.total > 0
                ? `${(page - 1) * PAGE_SIZE + 1}–${Math.min(page * PAGE_SIZE, data.total)} of ${data.total}`
                : "0 incidents"}
            </span>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="icon"
                onClick={() => goToPage(Math.max(1, page - 1))}
                disabled={page === 1}
                aria-label="Previous page"
              >
                <ChevronLeft className="h-4 w-4" aria-hidden="true" />
              </Button>
              <span className="font-mono text-xs tabular-nums text-muted-foreground">
                {page} / {totalPages}
              </span>
              <Button
                variant="outline"
                size="icon"
                onClick={() => goToPage(Math.min(totalPages, page + 1))}
                disabled={page >= totalPages}
                aria-label="Next page"
              >
                <ChevronRight className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

export default function IncidentsPage() {
  return (
    <Suspense
      fallback={
        <div className="flex flex-col gap-5">
          <PageHeader
            title="Incidents"
            description="Review and manage security incidents"
          />
          <Skeleton className="h-96" />
        </div>
      }
    >
      <IncidentsContent />
    </Suspense>
  );
}

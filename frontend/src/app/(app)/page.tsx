"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useMemo } from "react";
import { AlertTriangle, Clock, ScanSearch, Video } from "lucide-react";
import { api } from "@/lib/api";
import type { Camera, DashboardStats, Paginated } from "@/types";
import { useFetch } from "@/hooks/use-fetch";
import { useShell } from "@/components/shell/shell-context";
import { timeAgo } from "@/lib/time";
import { StatusDot } from "@/components/status-dot";
import { EmptyState, ErrorState, LoadingBlock } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { KpiTile } from "@/components/dashboard/kpi-tile";
import { KpiStat } from "@/components/dashboard/kpi-strip";
import { SiteTwinWidget } from "@/components/dashboard/site-twin-widget";
import {
  buildSparkline,
  useIncidentSeries,
} from "@/components/charts/use-incident-series";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";

const TrendChart = dynamic(
  () =>
    import("@/components/charts/trend-chart").then(
      (module) => module.TrendChart,
    ),
  {
    ssr: false,
    loading: () => (
      <Card className="h-full">
        <CardContent className="p-5">
          <Skeleton className="h-72" />
        </CardContent>
      </Card>
    ),
  },
);

const SeverityDonut = dynamic(
  () =>
    import("@/components/charts/severity-donut").then(
      (module) => module.SeverityDonut,
    ),
  {
    ssr: false,
    loading: () => (
      <Card className="h-full">
        <CardContent className="p-5">
          <Skeleton className="h-56" />
        </CardContent>
      </Card>
    ),
  },
);

const ClassBars = dynamic(
  () =>
    import("@/components/charts/class-bars").then((module) => module.ClassBars),
  {
    ssr: false,
    loading: () => (
      <Card className="h-full">
        <CardContent className="p-5">
          <Skeleton className="h-56" />
        </CardContent>
      </Card>
    ),
  },
);

export default function DashboardPage() {
  const {
    data: stats,
    loading,
    error,
    refetch,
  } = useFetch<DashboardStats>(() => api.getDashboardStats(), []);

  const {
    data: camerasData,
    loading: camerasLoading,
    error: camerasError,
    refetch: refetchCameras,
  } = useFetch<Paginated<Camera>>(() => api.getCameras({ page_size: 100 }), []);

  const series = useIncidentSeries();
  const { refetch: refetchSeries } = series;
  const { incidents: feedIncidents } = useShell();

  useEffect(() => {
    const timer = window.setInterval(() => {
      refetch();
      refetchCameras();
      refetchSeries();
    }, 30000);
    return () => window.clearInterval(timer);
  }, [refetch, refetchCameras, refetchSeries]);

  const cameras = useMemo(() => {
    const items = camerasData?.items ?? [];
    return [...items].sort((a, b) => {
      const aOnline = a.status === "online" ? 1 : 0;
      const bOnline = b.status === "online" ? 1 : 0;
      if (aOnline !== bOnline) return aOnline - bOnline;
      return a.name.localeCompare(b.name);
    });
  }, [camerasData]);

  const offlineCameras = useMemo(
    () => cameras.filter((camera) => camera.status !== "online"),
    [cameras],
  );

  const spark = useMemo(
    () => buildSparkline(series.incidents),
    [series.incidents],
  );

  const lastIncident = series.incidents[0];
  const pending = stats?.pending_incidents ?? 0;
  const caption =
    series.total > series.incidents.length
      ? `Based on the latest ${series.incidents.length} of ${series.total} incidents`
      : `Based on the latest ${series.incidents.length} incidents`;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Dashboard"
        description="System overview and key metrics"
        actions={
          <Button asChild className="gap-1.5">
            <Link href="/detect">
              <ScanSearch className="h-4 w-4" aria-hidden="true" />
              New detection
            </Link>
          </Button>
        }
      />

      {error ? <ErrorState message={error} onRetry={refetch} /> : null}

      <div className="flex flex-col gap-3">
        {loading && !stats ? (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {Array.from({ length: 3 }).map((_, index) => (
              <Skeleton key={index} className="h-36" />
            ))}
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <KpiTile
                label="Pending review"
                icon={Clock}
                value={pending}
                featured
                tone={pending > 0 ? "critical" : "ok"}
                allClear={pending === 0}
                href="/incidents?status=pending_review"
                footer={
                  pending === 0 && lastIncident ? (
                    <p className="text-xs text-muted-foreground">
                      Last incident {timeAgo(lastIncident.first_seen_at)}
                    </p>
                  ) : pending > 0 ? (
                    <p className="text-xs text-muted-foreground">
                      Awaiting operator review
                    </p>
                  ) : null
                }
              />
              <KpiTile
                label="Cameras online"
                icon={Video}
                valueText={`${stats?.online_cameras ?? 0}/${stats?.total_cameras ?? 0}`}
                ring={{
                  value: stats?.online_cameras ?? 0,
                  total: stats?.total_cameras ?? 0,
                }}
                href="/cameras"
                footer={
                  <p className="text-xs text-muted-foreground">
                    online / configured
                  </p>
                }
              />
              <KpiTile
                label="Incidents · last 24h"
                icon={AlertTriangle}
                value={stats?.incidents_last_24h ?? 0}
                spark={spark}
                footer={
                  <p className="text-xs text-muted-foreground">new detections</p>
                }
              />
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <KpiStat
                label="High risk open"
                value={stats?.very_high_risk_incidents ?? 0}
                tone="warning"
                href="/incidents"
                hint="critical or high"
              />
              <KpiStat
                label="Verified"
                value={stats?.verified_incidents ?? 0}
                tone="ok"
                hint="all time"
              />
              <KpiStat
                label="Dismissed"
                value={stats?.dismissed_incidents ?? 0}
                hint="all time"
              />
            </div>
          </>
        )}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="lg:col-span-8">
          <TrendChart
            incidents={series.incidents}
            loading={series.loading}
            error={series.error}
            onRetry={series.refetch}
            caption={caption}
          />
        </div>
        <div className="lg:col-span-4">
          <SiteTwinWidget cameras={cameras} incidents={feedIncidents} />
        </div>
        <div className="lg:col-span-4">
          <SeverityDonut
            incidents={series.incidents}
            loading={series.loading}
            error={series.error}
            onRetry={series.refetch}
          />
        </div>
        <div className="lg:col-span-4">
          <ClassBars
            incidents={series.incidents}
            loading={series.loading}
            error={series.error}
            onRetry={series.refetch}
          />
        </div>
        <div className="lg:col-span-4">
          <Card className="h-full">
            <CardHeader className="flex flex-row items-center justify-between pb-3">
              <CardTitle className="text-base">Camera health</CardTitle>
              <Button asChild variant="ghost" size="sm">
                <Link href="/cameras">View all</Link>
              </Button>
            </CardHeader>
            <CardContent>
              {camerasError ? (
                <ErrorState message={camerasError} onRetry={refetchCameras} />
              ) : camerasLoading && cameras.length === 0 ? (
                <LoadingBlock rows={5} />
              ) : cameras.length === 0 ? (
                <EmptyState
                  title="No cameras configured"
                  description="Add a camera to start monitoring zones and rules."
                  icon={Video}
                  action={
                    <Button asChild size="sm" variant="outline">
                      <Link href="/cameras">Add camera</Link>
                    </Button>
                  }
                />
              ) : offlineCameras.length === 0 ? (
                <div className="flex items-center gap-2.5 py-2 text-sm text-muted-foreground">
                  <StatusDot online />
                  All {cameras.length} cameras online
                </div>
              ) : (
                <ul className="divide-y divide-border">
                  {offlineCameras.slice(0, 8).map((camera) => (
                    <li
                      key={camera.id}
                      className="flex items-center gap-2.5 py-2 first:pt-0 last:pb-0"
                    >
                      <StatusDot online={false} />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm">{camera.name}</p>
                        <p className="text-[11px] text-muted-foreground">
                          Offline
                          {camera.inference_enabled
                            ? ` · inference ${camera.inference_fps ?? "—"} fps`
                            : " · inference off"}
                        </p>
                      </div>
                      <span className="text-[11px] text-muted-foreground">
                        {camera.source_type}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

"use client";

import { Plus, TriangleAlert, Video } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { FormField, FormSection } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  EmptyState,
  ErrorState,
  LoadingBlock,
} from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { StatusDot } from "@/components/status-dot";
import { SeverityBadge, StatusBadge } from "@/components/status-badges";
import { classInfo } from "@/lib/labels";

const TOKENS = [
  ["background", "var(--background)"],
  ["surface-1", "var(--surface-1)"],
  ["surface-2", "var(--surface-2)"],
  ["surface-3", "var(--surface-3)"],
  ["border-strong", "var(--border-strong)"],
  ["muted-foreground", "var(--muted-foreground)"],
  ["foreground", "var(--foreground)"],
  ["primary", "var(--primary)"],
  ["sev-critical", "var(--sev-critical)"],
  ["sev-high", "var(--sev-high)"],
  ["sev-medium", "var(--sev-medium)"],
  ["sev-low", "var(--sev-low)"],
  ["ok", "var(--ok)"],
] as const;

const SEVERITIES = ["critical", "very_high", "high", "medium", "low", "other"];
const STATUSES = [
  "detected",
  "pending_review",
  "verified",
  "dismissed",
  "merged",
  "notification_failed",
];
const CLASSES = [
  "firearm",
  "melee_weapon",
  "explosive",
  "blunt_weapon",
  "fire_smoke",
  "tool",
  "person",
  "fall",
  "violence",
  "crowd",
];

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="space-y-4">
      <h2 className="text-lg font-semibold tracking-tight">{title}</h2>
      {children}
      <Separator />
    </section>
  );
}

export function StyleguideContent() {
  return (
    <main className="mx-auto max-w-5xl space-y-10 p-8">
      <PageHeader
        title="Obsidian Ops — Styleguide"
        description="Dev-only reference for tokens, primitives, and Operate-mode patterns."
        actions={
          <Button size="sm" variant="outline" className="gap-1.5">
            <Plus className="h-4 w-4" aria-hidden="true" />
            Example action
          </Button>
        }
      />

      <Section title="Tokens">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
          {TOKENS.map(([name, value]) => (
            <div key={name} className="space-y-2">
              <div
                className="h-14 rounded-md border border-border-strong"
                style={{ background: value }}
              />
              <p className="text-xs text-muted-foreground">{name}</p>
            </div>
          ))}
        </div>
      </Section>

      <Section title="Glass (optional HUD only)">
        <p className="text-sm text-muted-foreground">
          Reserved for rare overlays. Shell chrome, dialogs, and toasts use solid
          surfaces — not decorative blur.
        </p>
        <div
          className="grid gap-4 rounded-lg border border-border p-6 sm:grid-cols-2"
          style={{
            backgroundImage:
              "repeating-linear-gradient(45deg, var(--surface-3) 0 12px, var(--surface-1) 12px 24px)",
          }}
        >
          <div className="glass rounded-lg border border-border-strong p-4">
            <p className="text-sm font-medium">.glass</p>
            <p className="text-xs text-muted-foreground">blur 12px</p>
          </div>
          <div className="glass-hud rounded-lg border border-border-strong p-4">
            <p className="text-sm font-medium">.glass-hud</p>
            <p className="text-xs text-muted-foreground">blur 16px</p>
          </div>
        </div>
      </Section>

      <Section title="Typography">
        <div className="space-y-2">
          <p className="text-2xl font-semibold tracking-tight">Heading 24</p>
          <p className="text-lg font-semibold">Heading 18</p>
          <p className="text-base font-semibold">Heading 16</p>
          <p className="text-sm">Body 14 — default UI size.</p>
          <p className="text-xs text-muted-foreground">
            Caption 12 — secondary.
          </p>
          <p className="font-mono text-sm tabular-nums">0123456789 — metrics</p>
        </div>
      </Section>

      <Section title="Buttons (≈44px targets)">
        <div className="flex flex-wrap items-center gap-3">
          <Button>Primary</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="outline">Outline</Button>
          <Button variant="ghost">Ghost</Button>
          <Button variant="destructive">Destructive</Button>
          <Button variant="link">Link</Button>
          <Button size="sm">Small</Button>
          <Button size="lg">Large</Button>
          <Button size="icon" aria-label="Icon button" variant="outline">
            <TriangleAlert className="h-4 w-4" />
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">
          Press feedback uses a light scale; reduced-motion disables it.
        </p>
      </Section>

      <Section title="Status (color + text)">
        <div className="flex flex-wrap items-center gap-4 text-sm">
          <span className="inline-flex items-center gap-2">
            <StatusDot online />
            Online
          </span>
          <span className="inline-flex items-center gap-2">
            <StatusDot online={false} />
            Offline
          </span>
        </div>
        <div className="flex flex-wrap gap-3">
          <Badge>Default</Badge>
          <Badge variant="secondary">Secondary</Badge>
          <Badge variant="destructive">Destructive</Badge>
          <Badge variant="success">Success</Badge>
          <Badge variant="warning">Warning</Badge>
          <Badge variant="info">Info</Badge>
        </div>
        <div className="flex flex-wrap gap-3">
          {SEVERITIES.map((s) => (
            <SeverityBadge key={s} severity={s} />
          ))}
        </div>
        <div className="flex flex-wrap gap-3">
          {STATUSES.map((s) => (
            <StatusBadge key={s} status={s} />
          ))}
        </div>
      </Section>

      <Section title="Threat vocabulary">
        <div className="flex flex-wrap gap-3">
          {CLASSES.map((name) => {
            const info = classInfo(name);
            const Icon = info.icon;
            return (
              <span
                key={name}
                className="inline-flex items-center gap-2 rounded-md border border-border-strong bg-surface-2 px-3 py-1.5 text-[13px]"
              >
                <Icon className="h-4 w-4 text-muted-foreground" />
                {info.label}
              </span>
            );
          })}
        </div>
      </Section>

      <Section title="Feedback states">
        <div className="grid gap-4 lg:grid-cols-2">
          <ErrorState
            message="Example load failure"
            onRetry={() => undefined}
          />
          <EmptyState
            title="Nothing here yet"
            description="Empty states can carry a primary action."
            icon={Video}
            action={
              <Button size="sm" variant="outline">
                Add item
              </Button>
            }
          />
        </div>
        <LoadingBlock rows={3} className="max-w-md" />
      </Section>

      <Section title="Forms">
        <FormSection
          title="Example section"
          description="FormField + FormSection keep CRUD dialogs consistent."
          className="max-w-md"
        >
          <FormField
            id="sg-name"
            label="Camera name"
            hint="Shown in rails and incident rows."
          >
            <Input id="sg-name" placeholder="Gate 3 — North" />
          </FormField>
          <FormField label="Severity floor" error="Example field error">
            <Select defaultValue="medium">
              <SelectTrigger aria-label="Severity floor" aria-invalid>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="low">Low</SelectItem>
                <SelectItem value="medium">Medium</SelectItem>
                <SelectItem value="high">High</SelectItem>
                <SelectItem value="critical">Critical</SelectItem>
              </SelectContent>
            </Select>
          </FormField>
        </FormSection>
      </Section>

      <Section title="Alerts">
        <div className="space-y-3">
          <Alert>
            <TriangleAlert className="h-4 w-4" />
            <AlertTitle>Neutral info</AlertTitle>
            <AlertDescription>
              Default alert for ambient information.
            </AlertDescription>
          </Alert>
          <Alert variant="warning">
            <TriangleAlert className="h-4 w-4" />
            <AlertTitle>Warning</AlertTitle>
            <AlertDescription>A condition needs attention.</AlertDescription>
          </Alert>
          <Alert variant="destructive">
            <TriangleAlert className="h-4 w-4" />
            <AlertTitle>Critical</AlertTitle>
            <AlertDescription>Action required immediately.</AlertDescription>
          </Alert>
        </div>
      </Section>

      <Section title="Tabs & progress">
        <Tabs defaultValue="one">
          <TabsList>
            <TabsTrigger value="one">Overview</TabsTrigger>
            <TabsTrigger value="two">Events</TabsTrigger>
            <TabsTrigger value="three">Config</TabsTrigger>
          </TabsList>
          <TabsContent value="one" className="text-sm">
            Overview panel content.
          </TabsContent>
          <TabsContent value="two" className="text-sm">
            Events panel content.
          </TabsContent>
          <TabsContent value="three" className="text-sm">
            Config panel content.
          </TabsContent>
        </Tabs>
        <div className="max-w-sm space-y-2">
          <Progress value={72} />
          <Progress value={38} className="[&>div]:bg-sev-high" />
        </div>
      </Section>

      <Section title="Dialog & skeleton">
        <div className="flex items-center gap-4">
          <Dialog>
            <DialogTrigger asChild>
              <Button variant="outline">Open dialog</Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Confirm action</DialogTitle>
                <DialogDescription>
                  Dialogs use a solid surface-1 panel with a 160ms entrance.
                </DialogDescription>
              </DialogHeader>
              <div className="flex justify-end gap-2">
                <Button variant="ghost">Cancel</Button>
                <Button>Confirm</Button>
              </div>
            </DialogContent>
          </Dialog>
          <div className="w-48 space-y-2">
            <Skeleton className="h-4 w-3/4" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-1/2" />
          </div>
        </div>
      </Section>

      <Section title="Cards">
        <Card className="max-w-sm">
          <CardHeader>
            <CardTitle>Card title</CardTitle>
            <CardDescription>
              Soft top highlight, hairline border, surface-1 fill.
            </CardDescription>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Cards sit on <code className="font-mono text-xs">surface-1</code>{" "}
            with a <code className="font-mono text-xs">border</code> hairline.
          </CardContent>
        </Card>
      </Section>
    </main>
  );
}

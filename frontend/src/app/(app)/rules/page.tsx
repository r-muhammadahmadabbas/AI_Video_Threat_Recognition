"use client";

import { useState } from "react";
import { Edit, Loader2, Plus, Shield, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, apiErrorMessage } from "@/lib/api";
import { Camera, Paginated, ThreatRule, Zone } from "@/types";
import { useFetch } from "@/hooks/use-fetch";
import { SeverityBadge } from "@/components/status-badges";
import {
  EmptyState,
  ErrorState,
  LoadingBlock,
} from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { eventInfo, ruleLabel } from "@/lib/labels";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { FormField, FormSection } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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
// loitering + crowd_anomaly stay in the codebase but are temporarily off
// the product surface (see TEMPORARILY_DISABLED_RULE_TYPES in the worker).
const RULE_TYPES = [
  "restricted_zone_entry",
  "person_down",
  "fight",
  "weapon",
];
const SEVERITIES = ["low", "medium", "high", "critical"];

interface RuleForm {
  name: string;
  camera_id: number;
  zone_id?: number;
  rule_type: string;
  severity: string;
  cooldown_seconds: number;
  config_json: Record<string, unknown>;
  is_active: boolean;
}

const emptyForm: RuleForm = {
  name: "",
  camera_id: 0,
  zone_id: undefined,
  rule_type: "restricted_zone_entry",
  severity: "medium",
  cooldown_seconds: 60,
  config_json: {},
  is_active: true,
};

function RuleGlyph({ rule, className }: { rule: string; className?: string }) {
  const Icon = eventInfo(rule).icon;
  return <Icon className={className} aria-hidden="true" />;
}

export default function RulesPage() {
  const { data, loading, error, refetch } = useFetch<Paginated<ThreatRule>>(
    () => api.getRules({ page: 1, page_size: 50 }),
    [],
  );
  const { data: camerasData } = useFetch<Paginated<Camera>>(
    () => api.getCameras({ page_size: 100 }),
    [],
  );
  const { data: zonesData } = useFetch<Paginated<Zone>>(
    () => api.getZones({ page: 1, page_size: 100 }),
    [],
  );

  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<ThreatRule | null>(null);
  const [form, setForm] = useState<RuleForm>(emptyForm);
  const [configText, setConfigText] = useState("{}");
  const [configError, setConfigError] = useState(false);
  const [saving, setSaving] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState<ThreatRule | null>(
    null,
  );
  const [deleting, setDeleting] = useState(false);

  const cameraName = (cameraId: number) =>
    camerasData?.items.find((camera) => camera.id === cameraId)?.name ??
    `Camera #${cameraId}`;
  const zoneName = (zoneId?: number | null) =>
    zoneId
      ? (zonesData?.items.find((zone) => zone.id === zoneId)?.name ??
        `Zone #${zoneId}`)
      : "—";
  const zonesForCamera =
    zonesData?.items.filter((zone) => zone.camera_id === form.camera_id) ?? [];

  const openCreate = () => {
    setEditing(null);
    setForm(emptyForm);
    setConfigText("{}");
    setConfigError(false);
    setOpen(true);
  };

  const openEdit = (rule: ThreatRule) => {
    setEditing(rule);
    setForm({
      name: rule.name,
      camera_id: rule.camera_id,
      zone_id: rule.zone_id ?? undefined,
      rule_type: rule.rule_type,
      severity: rule.severity,
      cooldown_seconds: rule.cooldown_seconds,
      config_json: rule.config_json ?? {},
      is_active: rule.is_active,
    });
    setConfigText(JSON.stringify(rule.config_json ?? {}, null, 2));
    setConfigError(false);
    setOpen(true);
  };

  const handleConfigChange = (value: string) => {
    setConfigText(value);
    try {
      const parsed = JSON.parse(value);
      setForm((prev) => ({ ...prev, config_json: parsed }));
      setConfigError(false);
    } catch {
      setConfigError(true);
    }
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (configError) {
      toast.error("Config JSON is not valid");
      return;
    }
    if (!editing && !form.camera_id) {
      toast.error("Select a camera");
      return;
    }
    setSaving(true);
    try {
      if (editing) {
        await api.updateRule(editing.id, {
          name: form.name,
          zone_id: form.zone_id ?? null,
          rule_type: form.rule_type,
          severity: form.severity,
          cooldown_seconds: form.cooldown_seconds,
          config_json: form.config_json,
          is_active: form.is_active,
        });
        toast.success("Rule updated");
      } else {
        await api.createRule({
          ...form,
          zone_id: form.zone_id ?? null,
        });
        toast.success("Rule created");
      }
      setOpen(false);
      refetch();
    } catch (err) {
      toast.error(apiErrorMessage(err, "Could not save rule"));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!confirmingDelete) return;
    setDeleting(true);
    try {
      await api.deleteRule(confirmingDelete.id);
      toast.success("Rule deleted");
      setConfirmingDelete(null);
      refetch();
    } catch (err) {
      toast.error(apiErrorMessage(err, "Could not delete rule"));
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Threat rules"
        description="Configure detection rules for each camera"
        actions={
          <Button onClick={openCreate} className="gap-1.5">
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add rule
          </Button>
        }
      />

      {error ? <ErrorState message={error} onRetry={refetch} /> : null}

      <Card>
        <CardContent className="p-5">
          {loading && !data ? (
            <LoadingBlock rows={4} />
          ) : !data || data.items.length === 0 ? (
            <EmptyState
              title="No rules configured"
              description="Add rules to trigger incidents for weapons, falls, fights and more."
              icon={Shield}
              action={
                <Button onClick={openCreate} size="sm" className="gap-1.5">
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  Add rule
                </Button>
              }
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHeaderCell>Name</TableHeaderCell>
                  <TableHeaderCell>Camera</TableHeaderCell>
                  <TableHeaderCell>Zone</TableHeaderCell>
                  <TableHeaderCell>Type</TableHeaderCell>
                  <TableHeaderCell>Severity</TableHeaderCell>
                  <TableHeaderCell>Cooldown</TableHeaderCell>
                  <TableHeaderCell>Active</TableHeaderCell>
                  <TableHeaderCell className="text-right">
                    Actions
                  </TableHeaderCell>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.items.map((rule) => (
                  <TableRow key={rule.id}>
                    <TableCell className="font-medium">{rule.name}</TableCell>
                    <TableCell>{cameraName(rule.camera_id)}</TableCell>
                    <TableCell>{zoneName(rule.zone_id)}</TableCell>
                    <TableCell>
                      <span className="inline-flex items-center gap-2 text-sm">
                        <RuleGlyph
                          rule={rule.rule_type}
                          className="h-4 w-4 shrink-0 text-muted-foreground"
                        />
                        {ruleLabel(rule.rule_type)}
                      </span>
                    </TableCell>
                    <TableCell>
                      <SeverityBadge severity={rule.severity} />
                    </TableCell>
                    <TableCell>{rule.cooldown_seconds}s</TableCell>
                    <TableCell>
                      <Badge variant={rule.is_active ? "success" : "secondary"}>
                        {rule.is_active ? "Yes" : "No"}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right">
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => openEdit(rule)}
                        aria-label={`Edit rule ${rule.name}`}
                      >
                        <Edit className="h-4 w-4" aria-hidden="true" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => setConfirmingDelete(rule)}
                        aria-label={`Delete rule ${rule.name}`}
                        className="text-muted-foreground hover:text-sev-critical"
                      >
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editing ? "Edit rule" : "Add rule"}</DialogTitle>
            <DialogDescription>
              Bind a detection type to a camera, optionally scoped to a zone.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSubmit} className="flex flex-col gap-5">
            <FormSection title="Identity">
              <FormField id="rule-name" label="Name">
                <Input
                  id="rule-name"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  required
                />
              </FormField>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <FormField
                  label="Camera"
                  hint={
                    editing
                      ? "Camera cannot be changed after creation."
                      : undefined
                  }
                >
                  <Select
                    value={String(form.camera_id || "")}
                    onValueChange={(value) =>
                      setForm({
                        ...form,
                        camera_id: Number(value),
                        zone_id: undefined,
                      })
                    }
                    disabled={!!editing}
                  >
                    <SelectTrigger aria-label="Camera">
                      <SelectValue placeholder="Select camera" />
                    </SelectTrigger>
                    <SelectContent>
                      {camerasData?.items.map((camera) => (
                        <SelectItem key={camera.id} value={String(camera.id)}>
                          {camera.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </FormField>
                <FormField
                  label="Zone (optional)"
                  hint="Only zones for the selected camera are listed."
                >
                  <Select
                    value={form.zone_id ? String(form.zone_id) : "none"}
                    onValueChange={(value) =>
                      setForm({
                        ...form,
                        zone_id: value === "none" ? undefined : Number(value),
                      })
                    }
                  >
                    <SelectTrigger aria-label="Zone">
                      <SelectValue placeholder="No zone" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="none">No zone</SelectItem>
                      {zonesForCamera.map((zone) => (
                        <SelectItem key={zone.id} value={String(zone.id)}>
                          {zone.name} ({zone.zone_type})
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </FormField>
              </div>
            </FormSection>

            <FormSection title="Detection">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <FormField label="Rule type">
                  <Select
                    value={form.rule_type}
                    onValueChange={(value) =>
                      setForm({ ...form, rule_type: value })
                    }
                  >
                    <SelectTrigger aria-label="Rule type">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {RULE_TYPES.map((type) => (
                        <SelectItem key={type} value={type}>
                          {ruleLabel(type)}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </FormField>
                <FormField label="Severity">
                  <Select
                    value={form.severity}
                    onValueChange={(value) =>
                      setForm({ ...form, severity: value })
                    }
                  >
                    <SelectTrigger aria-label="Severity">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {SEVERITIES.map((severity) => (
                        <SelectItem
                          key={severity}
                          value={severity}
                          className="capitalize"
                        >
                          {severity}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </FormField>
              </div>
              <FormField id="rule-cooldown" label="Cooldown (seconds)">
                <Input
                  id="rule-cooldown"
                  type="number"
                  min={0}
                  max={3600}
                  value={form.cooldown_seconds}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      cooldown_seconds: Number(e.target.value),
                    })
                  }
                />
              </FormField>
              <FormField
                id="rule-config"
                label="Config (JSON)"
                error={configError ? "Invalid JSON" : undefined}
              >
                <textarea
                  id="rule-config"
                  value={configText}
                  onChange={(e) => handleConfigChange(e.target.value)}
                  spellCheck={false}
                  aria-invalid={configError || undefined}
                  className={`min-h-[90px] w-full rounded-md border bg-surface-2 px-3 py-2 font-mono text-xs ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                    configError
                      ? "border-sev-critical"
                      : "border-border-strong"
                  }`}
                />
              </FormField>
              <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="h-4 w-4 accent-primary"
                  checked={form.is_active}
                  onChange={(e) =>
                    setForm({ ...form, is_active: e.target.checked })
                  }
                />
                Active
              </label>
            </FormSection>

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={saving} className="gap-1.5">
                {saving && (
                  <Loader2
                    className="h-4 w-4 animate-spin"
                    aria-hidden="true"
                  />
                )}
                Save
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog
        open={confirmingDelete !== null}
        onOpenChange={(openState) => {
          if (!openState) setConfirmingDelete(null);
        }}
      >
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>Delete rule</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            Delete{" "}
            <span className="font-medium text-foreground">
              {confirmingDelete?.name}
            </span>
            ? This cannot be undone.
          </p>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setConfirmingDelete(null)}
              disabled={deleting}
            >
              Cancel
            </Button>
            <Button
              variant="destructive"
              onClick={handleDelete}
              disabled={deleting}
              className="gap-1.5"
            >
              {deleting && (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              )}
              Delete
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

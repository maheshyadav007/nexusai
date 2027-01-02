"use client";

import { useLeadName } from "@/ui/client/home";
import { useEffect, useState } from "react";
import { ApiRequestError } from "@/ui/client/api";
import type { GuardRule, Permissions, QuietHours, SendCheckSettings, ToolInfo, ToolSection } from "@/ui/client/contracts.generated";
import { usePermissions, useSavePermissions } from "@/ui/client/sessions";
import { useAgentName, useGuardRules, useQuietHours, useSaveGuardRules, useSaveQuietHours, useSaveSendChecks, useSendChecks, useSetCap, useTestGuard, useToolCatalog, useUsage } from "@/ui/client/work";
import { useSettings, useUpdateSettings } from "@/ui/client/settings";
import { desktopApi } from "@/ui/client/desktop";
import { playChime } from "@/ui/client/sound";
import { Button } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { ExpandRow } from "@/ui/primitives/ExpandRow";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Field } from "@/ui/primitives/Field";
import { Icon } from "@/ui/icons";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input, Textarea } from "@/ui/primitives/Input";
import { Progress } from "@/ui/primitives/Progress";
import { Segmented } from "@/ui/primitives/Segmented";
import { Select } from "@/ui/primitives/Select";
import { SettingRow } from "@/ui/primitives/SettingRow";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Switch } from "@/ui/primitives/Switch";
import { useToast } from "@/ui/primitives/Toast";
import { TimeField } from "@/ui/shell/WhenFields";
import { MessagesPermission } from "./MessengerSettings";
import { t, type StringKey } from "@/ui/strings";

type Level = NonNullable<Permissions["command"]>;
type CheckLevel = NonNullable<SendCheckSettings["newer_reply"]>;

// Off, Ask, Auto: the one order, here and in Messenger.
const LEVEL_OPTIONS = [
  { value: "off", label: t("permissions.off") },
  { value: "ask", label: t("permissions.ask") },
  { value: "allow", label: t("permissions.allow") },
];

/** The one app-wide choice: tools that change things ask first, or just run. */
export function AgentPresets() {
  const permissions = usePermissions();
  const save = useSavePermissions();
  if (permissions.isPending) return <Skeleton className="h-6 w-full" />;
  if (permissions.isError) return <ErrorState title={t("permissions.error")} onRetry={() => void permissions.refetch()} />;
  return (
    <fieldset disabled={save.isPending}>
      <div className="flex items-center gap-4">
        <p className="min-w-0 flex-1 text-md text-ink-secondary">{t(permissions.data.yolo ? "permissions.allow.note" : "permissions.ask.note")}</p>
        <Segmented
          label={t("permissions.modes")}
          hideLabel
          value={permissions.data.yolo ? "auto" : "ask"}
          onChange={(id) => save.mutate({ ...permissions.data, yolo: id === "auto" })}
          options={[
            { value: "ask", label: t("permissions.ask") },
            { value: "auto", label: t("permissions.allow") },
          ]}
        />
      </div>
      {save.isError ? <ErrorState title={t("permissions.error")} /> : null}
    </fieldset>
  );
}

/** One row for a kind of thing Posty does, and each tool inside for the odd one out. Nothing is
 * chosen while they differ; a choice sets them all. */
function PermissionSection({ section, tools, value, update }: { section: ToolSection; tools: readonly ToolInfo[]; value: Permissions; update: (changes: Partial<Permissions>) => void }) {
  const levels = new Set(tools.map((tool) => tool.level));
  const common = levels.size === 1 ? (tools[0]?.level as Level) : undefined;
  const meta = [section.note, common ? "" : t("permissions.section.mixed")].filter(Boolean).join(" · ");
  const set = (names: readonly string[], level: string) => update({ tools: { ...value.tools, ...Object.fromEntries(names.map((name) => [name, level as Level])) } });
  return (
    <ExpandRow
      variant="plain"
      testid="permission-section"
      label={t("permissions.section.open", { name: section.name })}
      title={section.name}
      meta={meta}
      aside={<Segmented label={section.name} hideLabel value={common} options={LEVEL_OPTIONS as { value: Level; label: string }[]} onChange={(level) => set(tools.map((tool) => tool.name), level)} />}
    >
      {tools.map((tool) => (
        <SettingRow key={tool.name} label={tool.label} description={tool.description}>
          <Segmented label={tool.label} hideLabel value={tool.level} options={LEVEL_OPTIONS as { value: Level; label: string }[]} onChange={(level) => set([tool.name], level)} />
        </SettingRow>
      ))}
    </ExpandRow>
  );
}

export function PermissionsSettings() {
  const agent = useLeadName();
  const permissions = usePermissions();
  const catalog = useToolCatalog();
  const save = useSavePermissions();
  if (permissions.isPending || catalog.isPending) return <Skeleton className="h-6 w-full" />;
  if (permissions.isError || catalog.isError) return <ErrorState title={t("permissions.error")} onRetry={() => void permissions.refetch()} />;
  const value = permissions.data;
  const everything = value.yolo ?? false;
  const update = (changes: Partial<Permissions>) => save.mutate({ ...value, ...changes });
  const sections = (catalog.data.sections ?? []).map((section) => ({ section, tools: catalog.data.tools.filter((tool) => tool.section === section.name) })).filter((item) => item.tools.length);
  const messages = sections.find((item) => item.tools.some((tool) => tool.name === "messages_reply"));
  // What the big switch covers is greyed and kept while it's on. Messages go by each chat either way.
  const dim = `flex flex-col gap-5 ${everything ? "opacity-50" : ""}`;
  return (
    <div className="flex flex-col gap-5">
      <fieldset disabled={save.isPending} className="flex flex-col">
        <SettingRow label={t("permissions.everything")} description={t("permissions.everything.note")}>
          <Switch label={t("permissions.everything")} hideLabel checked={everything} onChange={(yolo) => update({ yolo })} />
        </SettingRow>
      </fieldset>
      <Card title={t("permissions.title", { agent })}>
        <fieldset disabled={save.isPending} className="flex flex-col">
          <fieldset disabled={everything} className={everything ? "opacity-50" : ""}>
            {sections.filter((item) => item !== messages).map(({ section, tools }) => (
              <PermissionSection key={section.name} section={section} tools={tools} value={value} update={update} />
            ))}
          </fieldset>
          {messages ? <MessagesPermission name={messages.section.name} /> : null}
        </fieldset>
      </Card>
      <fieldset disabled={save.isPending || everything} className={dim}>
        <Card title={t("permissions.safety")}>
          <SettingRow label={t("permissions.full")} description={t("permissions.commandsNote")}>
            <Switch label={t("permissions.full")} hideLabel checked={value.full_computer_access ?? false} onChange={(full_computer_access) => update({ full_computer_access })} />
          </SettingRow>
          <SharedFolders value={value} update={update} />
        </Card>
      </fieldset>
      {save.isError ? <ErrorState title={t("permissions.error")} /> : null}
    </div>
  );
}

/** Folders outside the Home the agents may use, each read only or read and write. In the desktop
 * app a folder is added with the system's own dialog; in a browser its path is typed. */
function SharedFolders({ value, update }: { value: Permissions; update: (changes: Partial<Permissions>) => void }) {
  const [typed, setTyped] = useState("");
  const [adding, setAdding] = useState(false);
  const folders = value.folders ?? [];
  const writable = value.writable_folders ?? [];
  const pick = desktopApi()?.pickFolder;
  const add = (path: string) => {
    if (path && !folders.includes(path)) update({ folders: [...folders, path] });
  };
  const access = (path: string, next: "read" | "write") =>
    update({ writable_folders: next === "write" ? [...writable.filter((item) => item !== path), path] : writable.filter((item) => item !== path) });
  const remove = (path: string) => update({ folders: folders.filter((item) => item !== path), writable_folders: writable.filter((item) => item !== path) });
  return (
    <div className="border-t border-line-subtle py-2">
      <SettingRow label={t("permissions.folders.title")} {...(folders.length ? {} : { description: t("permissions.folders.none") })}>
        <Button {...(pick ? {} : { "aria-expanded": adding })} onClick={() => (pick ? void pick().then((path) => add(path ?? "")) : setAdding(!adding))}>{t("permissions.folders.add")}</Button>
      </SettingRow>
      {pick || !adding ? null : (
        <form
          className="my-3 flex items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            add(typed.trim());
            setTyped("");
          }}
        >
          <div className="min-w-0 flex-1"><Field label={t("permissions.addFolder")}>{({ invalid, ...control }) => <Input autoFocus invalid={invalid} spellCheck={false} value={typed} onChange={(event) => setTyped(event.target.value)} {...control} />}</Field></div>
          <Button type="submit" disabled={!typed.trim()}>{t("memory.addAction")}</Button>
        </form>
      )}
      {folders.length ? (
        <ul data-testid="shared-folders" className="flex flex-col">
          {folders.map((path) => (
            <li key={path} className="flex flex-wrap items-center justify-between gap-3 border-t border-line-subtle py-3 first:border-t-0 first:pt-0">
              <span className="flex min-w-0 items-center gap-2">
                <Icon name="folder" className="h-4 w-4 shrink-0 text-ink-muted" />
                <span className="min-w-0 break-all font-mono text-sm text-ink-secondary">{path}</span>
              </span>
              <span className="flex shrink-0 items-center gap-2">
                <Segmented
                  label={t("permissions.folders.access", { folder: path })}
                  hideLabel
                  value={writable.includes(path) ? "write" : "read"}
                  options={[{ value: "read", label: t("permissions.folders.read") }, { value: "write", label: t("permissions.folders.write") }]}
                  onChange={(next) => access(path, next)}
                />
                <IconButton icon="close" label={t("tasks.remove", { title: path })} onClick={() => remove(path)} />
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

const CHECK_OPTIONS = [
  { value: "off", label: t("permissions.off") },
  { value: "warn", label: t("checks.warn") },
  { value: "block", label: t("checks.block") },
];

export function SendCheckSettingsCard() {
  const checks = useSendChecks();
  const save = useSaveSendChecks();
  if (!checks.data) return <Card title={t("checks.title")}><Skeleton className="h-6 w-full" /></Card>;
  const value = checks.data;
  const update = (changes: Partial<SendCheckSettings>) => save.mutate({ ...value, ...changes });
  return (
    <Card title={t("checks.title")} hideTitle>
      <SettingRow label={t("checks.external")}>
        <Segmented label={t("checks.external")} hideLabel value={value.external_recipient ?? "warn"} options={CHECK_OPTIONS as { value: CheckLevel; label: string }[]} onChange={(external_recipient) => update({ external_recipient })} />
      </SettingRow>
      <SettingRow label={t("checks.attachment")}>
        <Segmented label={t("checks.attachment")} hideLabel value={value.missing_attachment ?? "warn"} options={CHECK_OPTIONS as { value: CheckLevel; label: string }[]} onChange={(missing_attachment) => update({ missing_attachment })} />
      </SettingRow>
      <SettingRow label={t("checks.tooBig")}>
        <Segmented label={t("checks.tooBig")} hideLabel value={value.too_big ?? "block"} options={CHECK_OPTIONS as { value: CheckLevel; label: string }[]} onChange={(too_big) => update({ too_big })} />
      </SettingRow>
      <SettingRow label={t("checks.newer")}>
        <Segmented label={t("checks.newer")} hideLabel value={value.newer_reply ?? "warn"} options={CHECK_OPTIONS as { value: CheckLevel; label: string }[]} onChange={(newer_reply) => update({ newer_reply })} />
      </SettingRow>
      <SettingRow label={t("checks.undo")}>
        <span className="flex items-center gap-3 text-md text-ink-muted"><span className="w-header"><Input aria-label={t("checks.undo")} type="number" min={0} max={60} value={value.undo_seconds ?? 5} onChange={(event) => update({ undo_seconds: Number(event.target.value) })} /></span>{t("checks.seconds")}</span>
      </SettingRow>
    </Card>
  );
}

const ACTION_OPTIONS = [
  { value: "mask", label: t("guard.mask") },
  { value: "block", label: t("checks.block") },
];

export function GuardSettings() {
  const toast = useToast();
  const saved = useGuardRules();
  const save = useSaveGuardRules();
  const test = useTestGuard();
  const [rules, setRules] = useState<GuardRule[] | null>(null);
  const [sample, setSample] = useState(t("guard.sample"));
  useEffect(() => {
    if (saved.data && !rules) setRules(saved.data.rules);
  }, [saved.data, rules]);
  if (!rules) return <Skeleton className="h-6 w-full" />;
  const change = (index: number, changes: Partial<GuardRule>) => rules.map((rule, i) => (i === index ? { ...rule, ...changes } : rule));
  // Mask, Block and the switch save as they change; a pattern is saved with its button.
  const choose = (index: number, changes: Partial<GuardRule>) => {
    const next = change(index, changes);
    setRules(next);
    save.mutate({ rules: next });
  };
  return (
    <Card title={t("guard.hidden")}>
      {rules.map((rule, index) => (
        <div key={index} data-testid="guard-rule" role="group" aria-label={rule.name} className="flex items-center gap-4 border-b border-line-subtle py-2">
          <span className="min-w-0 flex-1 text-md text-ink-primary">{rule.name}</span>
          <Segmented label={t("guard.action")} hideLabel value={rule.action ?? "mask"} options={ACTION_OPTIONS as { value: NonNullable<GuardRule["action"]>; label: string }[]} onChange={(action) => choose(index, { action })} />
          <Switch label={rule.name} hideLabel checked={rule.enabled ?? true} onChange={(enabled) => choose(index, { enabled })} />
        </div>
      ))}
      <ExpandRow variant="plain" label={t("guard.patterns")} title={t("guard.patterns")}>
        {rules.map((rule, index) => (
          <Field key={index} label={rule.name}>{({ invalid, ...control }) => <Input invalid={invalid} className="font-mono" spellCheck={false} value={rule.pattern} onChange={(event) => setRules(change(index, { pattern: event.target.value }))} {...control} />}</Field>
        ))}
        <Field label={t("guard.sampleLabel")}>{({ invalid, ...control }) => <Textarea invalid={invalid} rows={2} value={sample} onChange={(event) => setSample(event.target.value)} {...control} />}</Field>
        <div className="flex gap-2">
          <Button loading={test.isPending} onClick={() => test.mutate({ rules, sample })}>{t("guard.test")}</Button>
          <Button variant="primary" loading={save.isPending} onClick={() => save.mutate({ rules }, { onSuccess: () => toast({ title: t("guard.saved") }) })}>{t("settings.save")}</Button>
        </div>
        {test.data ? (
          <div data-testid="guard-result" className="flex flex-col gap-1 rounded-md bg-surface-sunken p-3 text-md text-ink-primary">
            {(test.data.errors ?? []).map((error) => <p key={error} className="text-status-danger">{error}</p>)}
            <p className="whitespace-pre-wrap break-words font-mono text-sm">{test.data.masked}</p>
          </div>
        ) : null}
      </ExpandRow>
      {save.isError ? <ErrorState title={t("guard.saveError")} description={save.error instanceof ApiRequestError ? save.error.detail.message : ""} /> : null}
    </Card>
  );
}

/** One ranked line: a name, its figure and a thin bar against the largest. The first leads. */
export function Ranked({ rows }: { rows: readonly { key: string; label: string; value: number; shown: string }[] }) {
  const top = Math.max(1, ...rows.map((row) => row.value));
  return (
    <ul className="flex flex-col gap-3">
      {rows.map((row, index) => (
        <li key={row.key} className="flex flex-col gap-1">
          <span className="flex justify-between gap-3 text-md"><span className="truncate text-ink-primary">{row.label}</span><span className="shrink-0 tabular-nums text-ink-muted">{row.shown}</span></span>
          <Progress label={row.label} value={row.value} max={top} quiet={index > 0} />
        </li>
      ))}
    </ul>
  );
}

function LimitRow({ cap, value, save, saving }: { cap: "usage.cap" | "usage.cap.agent"; value: number; save: (tokens: number, done?: { onSuccess: () => void }) => void; saving: boolean }) {
  const [text, setText] = useState<string | null>(null);
  const limited = value > 0 || text !== null;
  return (
    <div className="flex flex-col">
      <SettingRow label={t(cap)} description={t(`${cap}.hint`)}>
        <Switch label={t(cap)} hideLabel checked={limited} onChange={(on) => { if (on) setText(String(value || "")); else { setText(null); save(0); } }} />
      </SettingRow>
      {limited ? (
        <form className="flex items-end gap-2 pt-2" onSubmit={(event) => { event.preventDefault(); save(Number(text ?? value), { onSuccess: () => setText(null) }); }}>
          <div className="flex-1"><Field label={t("usage.cap.amount")}>{({ invalid, ...control }) => <Input type="number" min={1} invalid={invalid} value={text ?? value} onChange={(event) => setText(event.target.value)} {...control} />}</Field></div>
          <Button type="submit" loading={saving}>{t("settings.save")}</Button>
        </form>
      ) : null}
    </div>
  );
}

/** A meter, not a limit: what the model was used for, today or this week. */
export function UsageSettings() {
  const [period, setPeriod] = useState<"today" | "week">("today");
  const usage = useUsage(period);
  const setCap = useSetCap();
  const name = useAgentName();
  if (!usage.data) return <Card title={t("usage.title")}><Skeleton className="h-6 w-full" /></Card>;
  const data = usage.data;
  const total = data.total ?? 0;
  const previous = data.previous ?? 0;
  const change = previous ? Math.round(((total - previous) / previous) * 100) : null;
  return (
    <Card title={t("usage.title")} description={t("usage.description")}>
      <div className="flex flex-col gap-5">
        <Segmented label={t("usage.period")} hideLabel value={period} options={[{ value: "today", label: t("usage.today") }, { value: "week", label: t("usage.week") }]} onChange={setPeriod} />
        <div className="flex flex-wrap gap-6">
          <span className="flex flex-col gap-1">
            <span data-testid="usage-total" className="text-display tabular-nums text-ink-primary">{total.toLocaleString()}</span>
            <span className="text-sm text-ink-muted">{change === null ? t("usage.tokens") : t(change >= 0 ? "usage.tokens.more" : "usage.tokens.less", { percent: Math.abs(change), than: t(period === "week" ? "usage.than.week" : "usage.than.today") })}</span>
          </span>
          <span className="flex flex-col gap-1">
            <span className="text-display tabular-nums text-ink-primary">{(data.calls ?? 0).toLocaleString()}</span>
            <span className="text-sm text-ink-muted">{t("usage.calls")}</span>
          </span>
        </div>
        {data.near_cap ? <p className="text-md text-status-warning">{t("usage.near")}</p> : null}
        {data.today.length ? (
          <section className="flex flex-col gap-2">
            <h3 className="text-sm font-medium text-ink-muted">{t("usage.byAgent")}</h3>
            <Ranked rows={data.today.map((row) => { const used = row.input_tokens + row.output_tokens; return { key: row.agent, label: name(row.agent) || row.agent, value: used, shown: t("usage.share", { tokens: used.toLocaleString(), percent: total ? Math.round((used / total) * 100) : 0 }) }; })} />
          </section>
        ) : <p className="text-md text-ink-muted">{t("usage.none")}</p>}
        {data.by_routine?.length ? (
          <section className="flex flex-col gap-2">
            <h3 className="text-sm font-medium text-ink-muted">{t("usage.byRoutine")}</h3>
            <Ranked rows={data.by_routine.map((row) => ({ key: row.title, label: row.title, value: row.tokens, shown: row.tokens.toLocaleString() }))} />
          </section>
        ) : null}
        <div className="flex flex-col gap-3">
          <LimitRow cap="usage.cap" value={data.daily_cap} save={(daily_cap, done) => setCap.mutate({ daily_cap }, done)} saving={setCap.isPending} />
          <LimitRow cap="usage.cap.agent" value={data.agent_cap ?? 0} save={(daily_cap, done) => setCap.mutate({ daily_cap, per_agent: true }, done)} saving={setCap.isPending} />
        </div>
      </div>
    </Card>
  );
}

const SOUND_KINDS = [
  { id: "urgent-mail", label: "sound.kind.urgent" },
  { id: "needs-you", label: "sound.kind.needsYou" },
  { id: "agent-finished", label: "sound.kind.finished" },
  { id: "reminder", label: "sound.kind.reminder" },
] as const;

function SoundSettings() {
  const settings = useSettings();
  const update = useUpdateSettings();
  const muted = settings.data?.sound_muted ?? false;
  const off = settings.data?.sound_off ?? [];
  return (
    <>
      <SettingRow label={t("sound.play")}>
        <div className="flex items-center justify-end gap-2">
          <Button variant="quiet" size="inline" onClick={playChime}>{t("sound.try")}</Button>
          <Switch label={t("sound.play")} hideLabel checked={!muted} onChange={(on) => update.mutate({ sound_muted: !on })} />
        </div>
      </SettingRow>
      {/* Each kind is its sound and its pop-up together (ST-5). */}
      <p className="pt-3 text-sm text-ink-muted">{t("notifications.kinds")}</p>
      {SOUND_KINDS.map((kind) => (
        <SettingRow key={kind.id} label={t(kind.label)}>
          <div className="flex justify-end">
            <Switch label={t(kind.label)} hideLabel checked={!off.includes(kind.id)} onChange={(on) => update.mutate({ sound_off: on ? off.filter((item) => item !== kind.id) : [...off, kind.id] })} />
          </div>
        </SettingRow>
      ))}
    </>
  );
}

export function NotificationSettings() {
  const quiet = useQuietHours();
  const save = useSaveQuietHours();
  const toast = useToast();
  if (!quiet.data) return <Card title={t("notifications.title")}><Skeleton className="h-6 w-full" /></Card>;
  const value = quiet.data;
  const update = (changes: Partial<QuietHours>) => save.mutate({ ...value, ...changes });
  const allow = () => {
    const desktop = desktopApi();
    if (desktop) { void desktop.notify({ title: t("app.name"), body: t("notifications.test.body"), silent: false }).then(() => toast({ title: t("notifications.test.sent") })).catch(() => toast({ title: t("notifications.blocked") })); return; }
    if (typeof Notification === "undefined") { toast({ title: t("notifications.blocked") }); return; }
    void Notification.requestPermission().then((result) => toast({ title: t(result === "granted" ? "notifications.allowed" : "notifications.blocked") }));
  };
  return (
    <Card title={t("notifications.title")}>
      <SettingRow label={t("quiet.enabled")} description={t("quiet.description")}>
        <div className="flex justify-end"><Switch label={t("quiet.enabled")} hideLabel checked={value.enabled ?? false} onChange={(enabled) => update({ enabled })} /></div>
      </SettingRow>
      <SettingRow label={t("quiet.start")}>
        <TimeField label={t("quiet.start")} value={value.start ?? "22:00"} onChange={(start) => update({ start })} />
      </SettingRow>
      <SettingRow label={t("quiet.end")}>
        <TimeField label={t("quiet.end")} value={value.end ?? "07:00"} onChange={(end) => update({ end })} />
      </SettingRow>
      <SettingRow label={t("quiet.limit")}>
        <Input className="py-1" aria-label={t("quiet.limit")} type="number" min={0} value={value.channel_daily_limit ?? 20} onChange={(event) => update({ channel_daily_limit: Number(event.target.value) })} />
      </SettingRow>
      <SettingRow label={t("notifications.tokenAlerts")}>
        <div className="flex justify-end"><Switch label={t("notifications.tokenAlerts")} hideLabel checked={value.token_alerts ?? false} onChange={(token_alerts) => update({ token_alerts })} /></div>
      </SettingRow>
      <SoundSettings />
      <SettingRow label={t("notifications.browser")}>
        <div className="flex justify-end"><Button onClick={allow}>{t("notifications.test")}</Button></div>
      </SettingRow>
    </Card>
  );
}

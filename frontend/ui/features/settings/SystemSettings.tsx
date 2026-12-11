"use client";

import { DesktopUpdates } from "./DesktopUpdates";
import { copyText } from "@/ui/client/browser";
import { useEffect, useState } from "react";
import { RecoverySettings } from "@/ui/features/home/RecoveryKey";
import { useHomeStatus, useResetEverything } from "@/ui/client/home";
import { ApiRequestError } from "@/ui/client/api";
import { useDiagnostics, useExportData, useNetworkCheck, useResources } from "@/ui/client/system";
import { useDeveloperOptions, useUpdateSettings } from "@/ui/client/settings";
import { useRelativeTime } from "@/ui/client/format";
import { Ranked } from "./AgentSettings";
import { desktopApi, type StartupStatus } from "@/ui/client/desktop";
import { Button } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { Checkbox } from "@/ui/primitives/Checkbox";
import { Dialog } from "@/ui/primitives/Dialog";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Field } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";
import { SettingRow } from "@/ui/primitives/SettingRow";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { Switch } from "@/ui/primitives/Switch";
import { Pressable } from "@/ui/primitives/Pressable";
import { TextLink } from "@/ui/primitives/TextLink";
import { useToast } from "@/ui/primitives/Toast";
import { t, tn, type StringKey } from "@/ui/strings";

const gigabytes = (bytes: number) => new Intl.NumberFormat(undefined, { style: "unit", unit: "gigabyte", maximumFractionDigits: 0 }).format(bytes / 1024 ** 3);
// Below a gigabyte, in megabytes, so a new Home doesn't read "0 GB".
const used = (bytes: number) => (bytes < 1024 ** 3 ? new Intl.NumberFormat(undefined, { style: "unit", unit: "megabyte", maximumFractionDigits: 0 }).format(bytes / 1024 ** 2) : new Intl.NumberFormat(undefined, { style: "unit", unit: "gigabyte", maximumFractionDigits: 1 }).format(bytes / 1024 ** 3));

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-3 text-md">
      <dt className="text-ink-secondary">{label}</dt>
      <dd className="min-w-0 break-all text-right tabular-nums text-ink-primary">{value}</dd>
    </div>
  );
}

export function HomeSettings() {
  const home = useHomeStatus();
  const exporting = useExportData();
  const diagnostics = useDiagnostics();
  return (
    <Card title={t("settings.section.home")} description={t("settings.home.description")}>
      <dl className="flex flex-col gap-2">
        <Row label={t("home.location")} value={home.data?.path ?? ""} />
        {diagnostics.data ? <Row label={t("settings.home.used")} value={used(diagnostics.data.used_bytes ?? 0)} /> : null}
        {diagnostics.data ? <Row label={t("settings.home.free")} value={gigabytes(diagnostics.data.free_bytes)} /> : null}
      </dl>
      <section aria-label={t("export.title")} className="mt-5 flex flex-col gap-3 border-t border-line-subtle pt-4">
        <h3 className="text-md font-medium text-ink-primary">{t("export.title")}</h3>
        <p className="text-md text-ink-secondary">{t("export.what")}</p>
        <div className="flex flex-wrap items-center gap-3">
          <Button loading={exporting.isPending} onClick={() => exporting.mutate()}>{t("export.start")}</Button>
          {exporting.data ? <span data-testid="export-folder" className="min-w-0 break-all text-sm text-ink-muted">{t("export.into", { folder: exporting.data.folder })}</span> : null}
        </div>
      </section>
      <section aria-label={t("recovery.title")} className="mt-5 flex flex-col gap-3 border-t border-line-subtle pt-4">
        <h3 className="text-md font-medium text-ink-primary">{t("recovery.title")}</h3>
        <RecoverySettings />
      </section>
    </Card>
  );
}

/** How the desktop app runs on this computer. The browser has none of it, so it shows nothing there. */
export function ComputerSettings() {
  const toast = useToast();
  const [status, setStatus] = useState<StartupStatus | null>(null);
  useEffect(() => {
    void desktopApi()?.startup?.("status").then(setStatus).catch(() => {});
  }, []);
  const startup = desktopApi()?.startup;
  if (!startup || !status?.supported) return null;
  const change = (enabled: boolean) => void startup("set", enabled).then(setStatus).catch(() => toast({ title: t("settings.computer.failed") }));
  return (
    <Card title={t("settings.computer.title")} description={t("settings.computer.description")}>
      <SettingRow label={t("settings.computer.startup")} description={t("settings.computer.startup.note")}>
        <Switch label={t("settings.computer.startup")} hideLabel checked={status.enabled} onChange={change} />
      </SettingRow>
    </Card>
  );
}

export function NetworkSettings() {
  const toast = useToast();
  const diagnostics = useDiagnostics();
  const check = useNetworkCheck();
  const copy = (report: string) => void copyText(report).then(() => toast({ title: t("settings.network.copied") }));
  return (
    <Card title={t("settings.section.network")} description={t("settings.network.description")}>
      <div className="flex flex-col items-start gap-4">
        {diagnostics.isPending ? <Skeleton /> : null}
        {diagnostics.isError ? <ErrorState title={t("settings.network.error")} onRetry={() => void diagnostics.refetch()} /> : null}
        {diagnostics.data ? (
          <dl className="flex w-full flex-col gap-2">
            <Row label={t("settings.network.proxy")} value={diagnostics.data.proxy ?? t("settings.network.noProxy")} />
            <Row label={t("settings.network.system")} value={diagnostics.data.platform} />
            <Row label={t("settings.network.failed")} value={String(diagnostics.data.failed_events)} />
          </dl>
        ) : null}
        <div className="flex flex-wrap gap-3">
          <Button loading={check.isPending} onClick={() => check.mutate()}>
            {t("settings.network.check")}
          </Button>
          {diagnostics.data ? <Button onClick={() => copy(diagnostics.data.report)}>{t("settings.network.copy")}</Button> : null}
        </div>
        {check.isError ? <ErrorState title={t("settings.network.checkError")} /> : null}
        {check.data ? (
          <ul data-testid="network-results" className="flex w-full flex-col gap-2">
            {check.data.checks.map((item) => (
              <li key={item.name} className="flex items-center gap-2 text-md text-ink-secondary">
                <StatusDot tone={item.ok ? "done" : "failed"} />
                <span className="text-ink-primary">{item.name}</span>
                <span className="min-w-0 truncate text-sm text-ink-muted">{item.ok ? item.host : item.detail}</span>
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </Card>
  );
}

/** It can't be undone, so it says what goes and asks for the word to be typed. */
export function ResetSettings() {
  const reset = useResetEverything();
  const [open, setOpen] = useState(false);
  const [word, setWord] = useState("");
  const [keepModels, setKeepModels] = useState(true);
  const required = t("reset.word");
  const run = () => {
    if (reset.isPending) return;
    reset.mutate(
      { confirm: word, keep_models: keepModels },
      {
        onSuccess: () => {
          try {
            localStorage.clear();
          } catch {
            // Blocked storage has nothing in it to clear.
          }
          // A full reload, so nothing from before the reset is left in memory.
          window.location.assign("/");
        },
      },
    );
  };
  return (
    <Card title={t("reset.title")} description={t("reset.description")}>
      <Dialog
        title={t("reset.dialog")}
        open={open}
        onOpenChange={(next) => {
          if (reset.isPending) return;
          setOpen(next);
          setWord("");
        }}
        trigger={<Button variant="danger">{t("reset.open")}</Button>}
      >
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (word === required) run();
          }}
        >
          <div className="flex flex-col gap-1 text-md text-ink-secondary">
            <p className="text-ink-primary">{t("reset.gone")}</p>
            <ul className="flex list-disc flex-col gap-1 pl-5">
              <li>{t("reset.gone.mail")}</li>
              <li>{t("reset.gone.organization")}</li>
              <li>{t("reset.gone.files")}</li>
              <li>{t("reset.gone.settings")}</li>
              <li>{t("reset.gone.signins")}</li>
            </ul>
            <p className="mt-2 text-sm text-ink-muted">{t("reset.stays")}</p>
          </div>
          <Checkbox checked={keepModels} onChange={setKeepModels} disabled={reset.isPending} label={t("reset.keepModels")} />
          <Field label={t("reset.confirm", { word: required })}>{({ invalid, ...control }) => <Input autoComplete="off" spellCheck={false} invalid={invalid} value={word} onChange={(event) => setWord(event.target.value)} {...control} />}</Field>
          {reset.isError ? <ErrorState title={t("reset.failed")} description={reset.error instanceof ApiRequestError ? reset.error.detail.message : t("reset.failed.note")} /> : null}
          <div>
            <Button type="submit" variant="danger" loading={reset.isPending} disabled={word !== required}>{t("reset.action")}</Button>
          </div>
        </form>
      </Dialog>
    </Card>
  );
}

// Like a phone's developer options: seven taps on the version, counting down from the third.
const DEVELOPER_TAPS = 7;
const COUNT_FROM = 3;

export function AboutSettings() {
  const diagnostics = useDiagnostics();
  const toast = useToast();
  const developer = useDeveloperOptions();
  const update = useUpdateSettings();
  const [taps, setTaps] = useState(0);
  const tap = () => {
    if (developer) {
      toast({ title: t("developer.already") });
      return;
    }
    const next = taps + 1;
    setTaps(next);
    if (next >= DEVELOPER_TAPS) {
      update.mutate({ developer_options: true }, { onSuccess: () => toast({ title: t("developer.on") }) });
      setTaps(0);
    } else if (next >= COUNT_FROM) {
      toast({ title: tn("developer.tapsLeft", DEVELOPER_TAPS - next) });
    }
  };
  return (
    <Card title={t("settings.section.about")} description={t("app.description")}>
      <dl className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-4">
          <dt className="text-md text-ink-secondary">{t("settings.about.version")}</dt>
          <dd><Pressable data-testid="about-version" onClick={tap} className="focus-ring rounded-sm px-1 text-md tabular-nums text-ink-primary">{diagnostics.data?.version ?? ""}</Pressable></dd>
        </div>
      </dl>
      <p className="mt-4 text-md text-ink-secondary">{t("settings.about.what")}</p>
      <section aria-label={t("settings.about.team")} className="mt-4 flex flex-col gap-1">
        <h3 className="text-md font-medium text-ink-primary">{t("settings.about.team")}</h3>
        <p data-testid="team-member" className="text-md text-ink-secondary">{t("settings.about.member")}</p>
      </section>
      {/* What changed in each update will be told here; not yet (2026-12 look). */}
      <p data-testid="whats-new-soon" className="mt-4 flex items-center justify-between gap-4 text-md text-ink-muted">
        {t("settings.nav.whatsNew")}
        <span className="text-sm">{t("settings.soon")}</span>
      </p>
    <DesktopUpdates />
    </Card>
  );
}

const MB = 1024 * 1024;
const SECONDS_IN_MINUTE = 60;

/** What the app costs this computer: memory by part and processor, measured when opened. */
export function ResourceSettings() {
  const resources = useResources();
  const relative = useRelativeTime();
  const data = resources.data;
  return (
    <Card title={t("resources.title")} description={t("resources.description")}>
      {!data ? <Skeleton className="h-6 w-full" /> : (
        <div className="flex flex-col gap-5">
          <div className="flex flex-wrap gap-6">
            <span className="flex flex-col gap-1"><span className="text-display tabular-nums text-ink-primary">{t("resources.mb", { size: Math.round(data.memory_bytes / MB).toLocaleString() })}</span><span className="text-sm text-ink-muted">{t("resources.memory")}</span></span>
            <span className="flex flex-col gap-1"><span className="text-display tabular-nums text-ink-primary">{t("job.percent", { percent: data.cpu_percent })}</span><span className="text-sm text-ink-muted">{t("resources.cpu")}</span></span>
          </div>
          <section className="flex flex-col gap-2">
            <h3 className="text-sm font-medium text-ink-muted">{t("resources.byPart")}</h3>
            <Ranked rows={data.parts.map((part) => ({ key: part.part, label: t(`resources.part.${part.part}` as StringKey), value: part.memory_bytes, shown: t("resources.mb", { size: Math.round(part.memory_bytes / MB).toLocaleString() }) }))} />
          </section>
          <p className="text-md tabular-nums text-ink-secondary">{t("resources.cpuTime", { when: relative(data.started), time: data.cpu_seconds < SECONDS_IN_MINUTE ? t("resources.seconds", { count: Math.round(data.cpu_seconds) }) : t("resources.minutes", { count: Math.round(data.cpu_seconds / SECONDS_IN_MINUTE).toLocaleString() }) })}</p>
          <SettingRow label={t("resources.battery")} description={t("resources.battery.hint")}>
            <Button variant="quiet" loading={resources.isFetching} onClick={() => void resources.refetch()}>{t("resources.again")}</Button>
          </SettingRow>
        </div>
      )}
    </Card>
  );
}

/** Developer options (TODO 38): what they show, and the switch that hides them again. */
export function DeveloperSettings() {
  const developer = useDeveloperOptions();
  const update = useUpdateSettings();
  const shown: readonly [StringKey, StringKey][] = [
    ["developer.logs", "developer.logs.what"],
    ["developer.map", "developer.map.what"],
    ["developer.prompt", "developer.prompt.what"],
  ];
  return (
    <Card title={t("developer.title")} description={t("developer.description")}>
      <SettingRow label={t("developer.show")}>
        <Switch label={t("developer.show")} hideLabel checked={developer} onChange={(on) => update.mutate({ developer_options: on })} />
      </SettingRow>
      <ul className="mt-2 flex flex-col">
        {shown.map(([name, what]) => (
          <li key={name} className="border-t border-line-subtle py-3">
            <p className="text-md text-ink-primary">{t(name)}</p>
            <p className="text-sm text-ink-muted">{t(what)}</p>
          </li>
        ))}
      </ul>
    </Card>
  );
}

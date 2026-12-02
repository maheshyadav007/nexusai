"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { RoutineDetail, RoutineRunRow } from "@/ui/client/contracts.generated";
import { useDateTime, useRelativeTime } from "@/ui/client/format";
import { useChecks, useRemoveRoutine, useRestoreRoutine, useRoutine, useRoutineSeen, useRunAgain, useRunRoutine, useSchedules, useSetRoutineEnabled, useSetRoutineInputs, useSkills, useTriggers } from "@/ui/client/work";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { SessionLink } from "@/ui/features/assistant/SessionLink";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input } from "@/ui/primitives/Input";
import { Menu, type MenuItem } from "@/ui/primitives/Menu";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { Switch } from "@/ui/primitives/Switch";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";
import { CheckForm } from "./CheckForm";
import { RoutineFacts, runTone, runWord } from "./RoutineParts";
import { ScheduleForm } from "./SchedulesScreen";
import { TriggerForm } from "./TriggerForm";

function Back() {
  return (
    <TextLink href="/agent/schedules" className="inline-flex items-center gap-1 text-sm text-ink-secondary">
      <Icon name="chevronLeft" className="h-4 w-4" />
      {t("routine.back")}
    </TextLink>
  );
}

/** The values this routine gives its skill, changed here for this routine only. */
function Inputs({ detail }: { detail: RoutineDetail }) {
  const routine = detail.routine;
  const skills = useSkills();
  const save = useSetRoutineInputs();
  const names = (skills.data?.skills ?? []).filter((skill) => (routine.skills ?? []).includes(skill.name)).flatMap((skill) => skill.arguments ?? []);
  const [values, setValues] = useState<Record<string, string>>(routine.arguments ?? {});
  if (!names.length) return null;
  const changed = names.some((arg) => (values[arg.name] ?? "") !== (routine.arguments?.[arg.name] ?? ""));
  return (
    <section aria-label={t("routine.inputs")} className="flex flex-col gap-2">
      <h2 className="text-md font-medium text-ink-primary">{t("routine.inputs")}</h2>
      <div className="flex flex-col gap-2 rounded-lg border border-line-subtle bg-surface-raised p-4">
        {names.map((arg) => (
          <label key={arg.name} className="flex items-center gap-4">
            <code className="w-guide shrink-0 font-mono text-sm text-ink-secondary">{arg.name}</code>
            <Input aria-label={arg.name} value={values[arg.name] ?? ""} placeholder={arg.default ?? ""} onChange={(event) => setValues({ ...values, [arg.name]: event.target.value })} />
          </label>
        ))}
        {changed ? <div><Button loading={save.isPending} onClick={() => save.mutate({ id: routine.id, arguments: values })}>{t("routine.inputs.save")}</Button></div> : null}
      </div>
    </section>
  );
}

function RunItem({ run }: { run: RoutineRunRow }) {
  const format = useDateTime();
  const again = useRunAgain();
  const needs = run.result === "needs_you" || run.result === "failed";
  return (
    <li data-testid="routine-run" className={`flex items-start gap-5 rounded-md px-3 py-3 ${needs ? "bg-surface-sunken" : ""}`}>
      <span className="w-folderList shrink-0 pt-1 text-sm tabular-nums text-ink-muted">{format(run.time)}</span>
      <span className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="flex items-center gap-2 text-md text-ink-primary">
          <StatusDot tone={runTone(run)} />
          {runWord(run)}
          {run.trial ? <span className="text-sm text-ink-muted">· {t("routine.run.try")}</span> : null}
        </span>
        {run.summary ? <span className="text-sm text-ink-secondary">{run.summary}</span> : null}
        {run.session ? <SessionLink className="text-sm" session={run.session}>{t("routine.run.open")}</SessionLink> : null}
      </span>
      {needs && !run.trial ? <Button loading={again.isPending} onClick={() => again.mutate(run.id)}>{t("routine.run.again")}</Button> : null}
    </li>
  );
}

/** When and what starts it, in the form it was made with. */
function EditForm({ detail, onDone }: { detail: RoutineDetail; onDone: () => void }) {
  const schedules = useSchedules();
  const triggers = useTriggers();
  const checks = useChecks();
  const routine = detail.routine;
  if (routine.kind === "time") {
    const row = (schedules.data?.schedules ?? []).find((item) => String(item.id) === routine.ref);
    return row ? <ScheduleForm initial={row} onSaved={onDone} /> : null;
  }
  if (routine.kind === "mail") {
    const row = (triggers.data?.triggers ?? []).find((item) => item.id === routine.ref);
    return row ? <TriggerForm initial={row} onSaved={onDone} /> : null;
  }
  const row = (checks.data?.checks ?? []).find((item) => String(item.id) === routine.ref);
  return row ? <CheckForm initial={row} onSaved={onDone} /> : null;
}

/** One routine: what it does in sentences, its inputs, and its runs, newest first. Header: Run
 *  now, its switch, and ⋯ More (Change in the chat, Edit, Versions, Remove). */
export function RoutinePage({ id }: { id: number }) {
  const detail = useRoutine(id);
  const enable = useSetRoutineEnabled();
  const run = useRunRoutine();
  const remove = useRemoveRoutine();
  const restore = useRestoreRoutine();
  const seen = useRoutineSeen();
  const assistant = useAssistant();
  const router = useRouter();
  const relative = useRelativeTime();
  const [editing, setEditing] = useState(false);
  const [removing, setRemoving] = useState(false);
  const opened = detail.data?.routine.id;
  // Opening it is looking: its line on Today goes (SKILLS_AND_ROUTINES_PLAN, decided 2026-12-02).
  useEffect(() => {
    if (opened != null) seen.mutate(opened);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [opened]);
  if (detail.isPending) return <div className="mx-auto max-w-reading p-6"><Skeleton className="h-40 w-full" /></div>;
  if (!detail.data) return <div className="mx-auto max-w-reading p-6"><Back /><EmptyState icon="schedules" title={t("routine.gone")} /></div>;
  const routine = detail.data.routine;
  const versions = detail.data.versions ?? [];
  const runs = detail.data.runs ?? [];
  const more: MenuItem[] = [
    { id: "change", label: t("routine.change"), onSelect: () => { assistant.newChat(); assistant.fill("new", t("routine.change.prompt", { name: routine.name })); assistant.setOpen(true); } },
    { id: "edit", label: t("routine.edit"), onSelect: () => setEditing(true) },
    { id: "versions", label: t("routine.versions"), disabled: versions.length < 2, items: versions.slice(1).map((version) => ({ id: `v${version.version}`, label: `${t("routine.version", { version: version.version, when: relative(version.time) })}${version.summary ? ` · ${version.summary}` : ""}`, onSelect: () => restore.mutate({ id: routine.id, version: version.version }) })) },
    { id: "remove", label: t("routine.remove"), danger: true, divider: true, onSelect: () => setRemoving(true) },
  ];
  return (
    <div className="mx-auto flex max-w-reading flex-col gap-6 p-6">
      <Back />
      <div className="flex items-start gap-4">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h1 className="font-serif text-title text-ink-primary">{routine.name}</h1>
          <p className="text-md text-ink-secondary">
            {routine.trigger}
            {routine.enabled ? (routine.next_run ? ` · ${t("routine.next", { when: relative(routine.next_run) })}` : "") : ` · ${t("routine.paused")}`}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {routine.kind !== "mail" ? <IconButton icon="retry" label={t("routine.runNow")} disabled={run.isPending} onClick={() => run.mutate(routine.id)} /> : null}
          <Menu label={t("routine.more")} trigger={<IconButton icon="more" label={t("routine.more")} />} items={more} />
          <Switch label={t("rules.enabled")} hideLabel checked={routine.enabled} onChange={(enabled) => enable.mutate({ id: routine.id, enabled })} />
        </div>
      </div>
      <RoutineFacts routine={routine} never />
      <Inputs key={routine.version} detail={detail.data} />
      <section aria-label={t("routine.runs")} className="flex flex-col gap-2">
        <h2 className="text-md font-medium text-ink-primary">{t("routine.runs")}</h2>
        {runs.length ? <ul className="flex flex-col gap-1">{runs.map((item) => <RunItem key={item.id} run={item} />)}</ul> : <p className="text-md text-ink-muted">{t("routine.runs.none")}</p>}
      </section>
      <Dialog title={routine.name} shape="drawer" open={editing} onOpenChange={setEditing}>
        <div className="-mx-5 min-h-0 flex-1 overflow-y-auto px-5 pb-5"><EditForm detail={detail.data} onDone={() => setEditing(false)} /></div>
      </Dialog>
      <Dialog title={t("routine.remove")} open={removing} onOpenChange={setRemoving}>
        <div className="flex flex-col gap-4">
          <p className="text-md text-ink-secondary">{t("routine.remove.confirm", { name: routine.name })}</p>
          <div className="flex justify-end gap-2">
            <Button onClick={() => setRemoving(false)}>{t("routine.cancel")}</Button>
            <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate(routine.id, { onSuccess: () => router.push("/agent/schedules") })}>{t("routine.remove")}</Button>
          </div>
        </div>
      </Dialog>
    </div>
  );
}

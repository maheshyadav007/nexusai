"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState, type ReactNode } from "react";
import type { Notification } from "@/ui/client/contracts.generated";
import { useRelativeTime } from "@/ui/client/format";
import { useNotifications } from "@/ui/client/notifications";
import { useRoutineRuns, useSchedules, useSetDefaults, useTriggers } from "@/ui/client/work";
import { SessionLink } from "@/ui/features/assistant/SessionLink";
import { Field } from "@/ui/primitives/Field";
import { ListRow } from "@/ui/primitives/List";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Folded, Section } from "@/ui/primitives/Section";
import { SettingRow } from "@/ui/primitives/SettingRow";
import { Switch } from "@/ui/primitives/Switch";
import { Select } from "@/ui/primitives/Select";
import { TextLink } from "@/ui/primitives/TextLink";
import { TimeField } from "@/ui/shell/WhenFields";
import { t, type StringKey } from "@/ui/strings";
import { Gone, Loading } from "../RoutinePage";
import { TriggerForm } from "../TriggerForm";
import { NEW_MAIL, NIGHT, TIME_CHECK, useBuiltIns, type BuiltIn } from "./builtIns";
import { nightGap } from "./nightGap";
import { NightRuns } from "./Nights";
import { NoRuns, Recent, RunList, RunTime } from "./Recent";
import { RoutineFrame, type InPlace } from "./RoutineFrame";
import { Fact, RoutineView } from "./RoutineView";
import { useRoutineActions } from "./useRoutineActions";

const OFF = "off";
const GAPS = [1, 2, 3, 4, 5, 6, 7] as const;
// What the check of times tells about.
const TOLD: ReadonlySet<string> = new Set(["reminder", "habit", "overdue", "follow-up"]);
const TOLD_FIRST = 8;

/** When one with a time runs, in place. How many days apart is the night shift's alone. */
function EditTime({ row, inPlace, onDone }: { row: BuiltIn; inPlace: InPlace; onDone: () => void }) {
  const schedules = useSchedules().data;
  const save = useSetDefaults();
  const night = row.key === NIGHT;
  const [gap, setGap] = useState(row.enabled ? String(schedules?.night_shift_every ?? 1) : OFF);
  const [time, setTime] = useState(row.time ?? "");
  const off = night && gap === OFF;
  const submit = () => save.mutate(!night ? { morning_brief_time: time } : off ? { night_shift_enabled: false } : { night_shift_enabled: true, night_shift_every: Number(gap), night_shift_time: time }, { onSuccess: onDone });
  return (
    <RoutineFrame inPlace={inPlace} name={row.name} ready={off || Boolean(time)} pending={save.isPending} error={save.error} submit={t("settings.save")} onSubmit={submit}>
      <Field label={t("routine.starts")}>
        {({ id }) => (
          <div className="grid grid-cols-2 gap-2">
            {night ? <Select id={id} label={t("routines.night.every")} value={gap} options={[{ value: OFF, label: t("routines.night.off") }, ...GAPS.map((days) => ({ value: String(days), label: nightGap(days) }))]} onChange={setGap} /> : null}
            {off ? null : <TimeField label={t("schedules.time")} value={time} onChange={setTime} />}
          </div>
        )}
      </Field>
    </RoutineFrame>
  );
}

function Edit({ row, inPlace, onDone }: { row: BuiltIn; inPlace: InPlace; onDone: () => void }) {
  const triggers = useTriggers();
  if (!row.trigger) return <EditTime row={row} inPlace={inPlace} onDone={onDone} />;
  const trigger = triggers.data?.triggers.find((one) => one.id === row.trigger);
  return trigger ? <TriggerForm initial={trigger} name={row.name} inPlace={inPlace} onSaved={onDone} /> : <Loading />;
}

const NIGHT_PARTS: { part: string; label: StringKey }[] = [{ part: "corrections", label: "nightShift.corrections" }, { part: "habits", label: "nightShift.habits" }, { part: "drafts", label: "nightShift.drafts" }];

/** What the night shift learns from besides the chats, and what it does after. What it learned stays when one is off. */
function NightParts() {
  const schedules = useSchedules().data;
  const save = useSetDefaults();
  const part = ({ part, label }: { part: string; label: StringKey }) => (
    <SettingRow key={part} label={t(label)}>
      <Switch label={t(label)} hideLabel disabled={!schedules?.night_shift_enabled || save.isPending} checked={schedules?.night_parts?.[part] ?? false} onChange={(on) => save.mutate({ night_parts: { [part]: on } })} />
    </SettingRow>
  );
  return (
    <div className="flex flex-col gap-5">
      <Section title={t("nightShift.learns")}>{NIGHT_PARTS.map(part)}</Section>
      <Section title={t("nightShift.after")}>{part({ part: "tidy", label: "nightShift.tidy" })}</Section>
      {save.isError ? <ErrorState title={t("nightShift.failed")} /> : null}
    </div>
  );
}

/** What a schedule or new mail started: each run, opening its chat. */
function Runs({ row }: { row: BuiltIn }) {
  const runs = useRoutineRuns(row.schedule !== null ? { schedule: row.schedule } : { trigger: row.trigger ?? "" });
  // A mail is read again from the Mail agent's settings, not from here.
  return <RunList runs={runs.data?.runs ?? []} again={row.trigger === null} />;
}

/** What the check of times told the person, newest first; a click opens what it was about. */
function Told() {
  const router = useRouter();
  const told = (useNotifications(null).data?.items ?? []).filter((item) => TOLD.has(item.kind));
  if (!told.length) return <NoRuns />;
  return (
    <Folded rows={told} first={TOLD_FIRST}>
      {(item: Notification) => {
        const { link } = item;
        return <ListRow key={item.id} plain testid="routine-run" leadWidth="day" lead={<RunTime time={item.time} />} title={item.title} {...(link ? { onOpen: () => router.push(link) } : {})} />;
      }}
    </Folded>
  );
}

function recentOf(row: BuiltIn): ReactNode {
  if (row.nights) return <Recent end={<TextLink href="/agent/memory" className="text-md">{t("nav.memory")}</TextLink>}><NightRuns row={row} /></Recent>;
  if (row.key === TIME_CHECK) return <Recent><Told /></Recent>;
  if (row.pipeline) {
    const { last_run, state, message } = row.pipeline;
    return <Recent>{last_run ? <ul><ListRow plain testid="routine-run" leadWidth="day" lead={<RunTime time={last_run} />} title={state === "problem" && message ? message : t("routines.state.done")} /></ul> : <NoRuns />}</Recent>;
  }
  return <Recent><Runs row={row} /></Recent>;
}

/** One that comes with the app: when it runs, what it does and how its runs went, on the same page
 *  as the person's own (2026-12-26; each kind opened its own way before). */
export function BuiltInPage({ id }: { id: string }) {
  const { rows, pending } = useBuiltIns();
  const router = useRouter();
  const editing = useSearchParams().get("edit") !== null;
  const relative = useRelativeTime();
  const triggers = useTriggers();
  const { items, dialogs } = useRoutineActions();
  const row = rows.find((one) => one.key === id);
  if (!row) return pending ? <Loading /> : <Gone />;
  const here = `/agent/schedules/built-in/${row.key}`;
  const back = () => router.replace(here);
  const state = !row.enabled ? t("routine.paused") : row.waiting ? t("routines.run.pending") : row.next && row.time ? t("routine.next", { when: relative(row.next) }) : "";
  const chat = row.trigger === NEW_MAIL ? triggers.data?.triggers.find((one) => one.id === NEW_MAIL)?.session : null;
  const pipeline = row.pipeline;
  const recent = recentOf(row);
  return (
    <section data-page aria-label={row.name} className="page-frame">
      {editing && row.editable ? <Edit row={row} inPlace={{ onCancel: back, below: recent }} onDone={back} /> : (
        <RoutineView
          name={row.name}
          items={items({ builtIn: row })}
          onEdit={row.editable ? () => router.replace(`${here}?edit=1`) : undefined}
          facts={
            <>
              <Fact name={t("routine.starts")}>{row.starts}{state ? <span className="ml-3 text-ink-muted">{state}</span> : null}</Fact>
              <Fact name={t("routine.does")}>{row.about}</Fact>
              {chat ? <Fact name={t("routines.view.chat")}><SessionLink session={chat}>{t("triggers.chat")}</SessionLink></Fact> : null}
              {(pipeline?.facts ?? []).map((fact) => <Fact key={fact.label} name={fact.label}>{fact.value}</Fact>)}
            </>
          }
        >
          {row.key === NIGHT ? <NightParts /> : null}
          {recent}
        </RoutineView>
      )}
      {dialogs}
    </section>
  );
}

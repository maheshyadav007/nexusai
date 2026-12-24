"use client";

import { useState } from "react";
import type { Schedule, ScheduleRow } from "@/ui/client/contracts.generated";
import { useRemoveSchedule, useSaveRoutine, useSaveSchedule } from "@/ui/client/work";
import { Button } from "@/ui/primitives/Button";
import { Field } from "@/ui/primitives/Field";
import { Input, Textarea } from "@/ui/primitives/Input";
import { Select } from "@/ui/primitives/Select";
import { t, type StringKey } from "@/ui/strings";
import { MoreOptions, runOptions, savedRunOptions } from "./RunOptions";
import { RoutineFrame, type InPlace } from "./routines/RoutineFrame";
import { DEFAULT_TIME, LAST_DAY, WEEKDAYS, monthName } from "./routines/useCadence";
import { useExtras } from "./routines/useExtras";

type Every = NonNullable<Schedule["every"]>;
const REPEATS: readonly Every[] = ["day", "weekdays", "week", "month", "year", "hour", "once"];
const MONTHS = Array.from({ length: 12 }, (_, index) => index + 1);
const PREP_TIME = "06:00";
const FRIDAY = 4;
const MONDAY = 0;

/** Ready-made schedules: a name, what to do and when, for the person to adjust before saving. */
export const TEMPLATES: readonly { title: StringKey; prompt?: StringKey; kind?: Schedule["kind"]; every: Every; time: string; weekday?: number }[] = [
  { title: "schedules.template.prep", kind: "daily-prep", every: "day", time: PREP_TIME },
  { title: "schedules.template.weekly", prompt: "schedules.template.weekly.prompt", every: "week", time: "17:00", weekday: FRIDAY },
  { title: "schedules.template.monday", prompt: "schedules.template.monday.prompt", every: "week", time: "09:00", weekday: MONDAY },
  { title: "schedules.template.deadlines", prompt: "schedules.template.deadlines.prompt", every: "day", time: DEFAULT_TIME },
];
export type Template = (typeof TEMPLATES)[number];

export const scheduleSaved = (row: ScheduleRow, enabled = row.enabled ?? true): Schedule => ({
  id: row.id ?? null,
  title: row.title,
  prompt: row.prompt ?? "",
  kind: row.kind ?? "prompt",
  every: row.every ?? "day",
  time: row.time ?? DEFAULT_TIME,
  timezone: row.timezone ?? null,
  weekday: row.weekday ?? 0,
  month_day: row.month_day ?? 1,
  month: row.month ?? 1,
  date: row.date ?? null,
  until: row.until ?? null,
  enabled,
  token_limit: row.token_limit ?? 0,
  context_mode: row.context_mode ?? null,
  keep_messages: row.keep_messages ?? null,
});

export function ScheduleForm({ initial, template, inPlace, onSaved }: { initial?: ScheduleRow; template?: Template | null; inPlace?: InPlace; onSaved: () => void }) {
  const save = useSaveSchedule();
  const change = useSaveRoutine();
  const extras = useExtras(inPlace?.detail);
  const remove = useRemoveSchedule();
  const [title, setTitle] = useState(initial?.title ?? (template ? t(template.title) : ""));
  const [prompt, setPrompt] = useState(initial?.prompt ?? (template?.prompt ? t(template.prompt) : ""));
  const [every, setEvery] = useState<Every>(initial?.every ?? template?.every ?? "day");
  const [time, setTime] = useState(initial?.time ?? template?.time ?? DEFAULT_TIME);
  const [weekday, setWeekday] = useState(String(initial?.weekday ?? template?.weekday ?? 0));
  const [date, setDate] = useState(initial?.date ?? "");
  const [monthDay, setMonthDay] = useState(String(initial?.month_day ?? 1));
  const [month, setMonth] = useState(String(initial?.month ?? 1));
  const [until, setUntil] = useState(initial?.until ?? "");
  const [timezone, setTimezone] = useState(initial?.timezone ?? "");
  const [options, setOptions] = useState(runOptions(initial));
  const kind = initial?.kind ?? template?.kind ?? "prompt";
  const isPrep = kind === "daily-prep";
  const values: Schedule = {
    ...(initial ? { id: initial.id ?? null, enabled: initial.enabled ?? true } : {}),
    kind,
    title: title.trim(),
    prompt,
    every,
    time,
    timezone: timezone.trim() || null,
    weekday: Number(weekday),
    month_day: Number(monthDay),
    month: Number(month),
    date: date || null,
    until: until || null,
    ...savedRunOptions(options),
  };
  const detail = inPlace?.detail;
  const submit = () => (detail ? change.mutate({ id: detail.routine.id, schedule: values, ...extras.values }, { onSuccess: onSaved }) : save.mutate(values, { onSuccess: onSaved }));
  // A routine that runs a skill can say all it does with it.
  const says = isPrep || Boolean(prompt.trim()) || Boolean(detail?.routine.skills.length);
  const when = (
    <Field label={t("routine.starts")}>
      {({ invalid, id }) => (
        <div className="grid grid-cols-2 gap-2">
          <Select id={id} label={t("schedules.every")} invalid={invalid} value={every} options={REPEATS.map((value) => ({ value, label: t(`schedules.repeat.${value}`) }))} onChange={(value) => setEvery(value as Every)} />
          {every === "year" ? <Select label={t("schedules.month")} value={month} options={MONTHS.map((value) => ({ value: String(value), label: monthName(value) }))} onChange={setMonth} /> : null}
          {every === "month" || every === "year" ? <Select label={t("schedules.monthDay")} value={monthDay} options={Array.from({ length: LAST_DAY }, (_, index) => ({ value: String(index + 1), label: index + 1 === LAST_DAY && every === "month" ? t("schedules.lastDay") : String(index + 1) }))} onChange={setMonthDay} /> : null}
          {every === "week" ? <Select label={t("schedules.weekday")} value={weekday} options={WEEKDAYS.map((key, index) => ({ value: String(index), label: t(key) }))} onChange={setWeekday} /> : null}
          {every === "once" ? <Input type="date" aria-label={t("schedules.date")} value={date} onChange={(event) => setDate(event.target.value)} /> : null}
          <Input type="time" required aria-label={t("schedules.time")} value={time} onChange={(event) => setTime(event.target.value)} />
        </div>
      )}
    </Field>
  );
  const what = (
    <Field label={t(isPrep ? "schedules.scope" : detail ? "routine.does" : "schedules.prompt")} {...(isPrep ? { hint: t("schedules.scope.hint") } : {})}>
      {({ invalid, ...control }) => <Textarea invalid={invalid} rows={3} className="grow-field" value={prompt} onChange={(event) => setPrompt(event.target.value)} {...control} />}
    </Field>
  );
  return (
    <RoutineFrame
      inPlace={inPlace}
      name={title}
      nameLabel={t("schedules.name")}
      onName={setTitle}
      ready={Boolean(title.trim() && time) && says && (every !== "once" || Boolean(date))}
      pending={save.isPending || change.isPending}
      error={save.error ?? change.error}
      submit={t(initial ? "settings.save" : "schedules.create")}
      onSubmit={submit}
      remove={initial?.id != null ? <Button variant="quiet" loading={remove.isPending} onClick={() => remove.mutate(initial.id as number, { onSuccess: onSaved })}>{t("schedules.remove")}</Button> : null}
    >
      {detail ? <>{when}{what}{extras.fields}</> : <>{what}{when}</>}
      <MoreOptions values={options} onChange={setOptions}>
        {every === "once" ? null : <Field label={t("schedules.until")} hint={t("schedules.until.hint")}>{({ invalid, ...control }) => <Input type="date" invalid={invalid} value={until} onChange={(event) => setUntil(event.target.value)} {...control} />}</Field>}
        <Field label={t("schedules.timezone")} hint={t("schedules.timezone.hint")}>{({ invalid, ...control }) => <Input {...control} invalid={invalid} value={timezone} onChange={(event) => setTimezone(event.target.value)} />}</Field>
      </MoreOptions>
    </RoutineFrame>
  );
}

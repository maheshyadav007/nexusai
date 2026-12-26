"use client";

import { useState } from "react";
import type { NightNote, NightRun, ScheduleList } from "@/ui/client/contracts.generated";
import { useDateTime, useRunTime } from "@/ui/client/format";
import { useMemory, useRunSchedule, useSetDefaults } from "@/ui/client/work";
import { SessionLink } from "@/ui/features/assistant/SessionLink";
import { useUndoMemory } from "@/ui/features/assistant/useUndoMemory";
import { TimeField } from "@/ui/shell/WhenFields";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { Field } from "@/ui/primitives/Field";
import { Reveal, Turn } from "@/ui/primitives/Motion";
import { Pressable } from "@/ui/primitives/Pressable";
import { Select } from "@/ui/primitives/Select";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";
import { Fact } from "./RoutineView";
import { nightGap } from "./nightGap";
import { nightWord } from "./nightWord";

const OFF = "off";
const GAPS = [1, 2, 3, 4, 5, 6, 7] as const;

/** Off, daily or every few days, and the time it starts. */
function When({ schedules }: { schedules: ScheduleList }) {
  const when = useDateTime();
  const save = useSetDefaults();
  const run = useRunSchedule();
  const id = schedules.night_shift_id;
  const waiting = schedules.night_shift_waiting ?? false;
  const running = schedules.nights?.[0]?.state === "running";
  const on = schedules.night_shift_enabled ?? false;
  const choose = (value: string) => save.mutate(value === OFF ? { night_shift_enabled: false } : { night_shift_enabled: true, night_shift_every: Number(value) });
  return (
    <div className="flex flex-col gap-2">
      <Field label={t("routines.night.every")}>
        {({ id: field }) => (
          <div className="grid grid-cols-2 gap-2">
            <Select id={field} label={t("routines.night.every")} value={on ? String(schedules.night_shift_every ?? 1) : OFF} disabled={save.isPending} options={[{ value: OFF, label: t("routines.night.off") }, ...GAPS.map((days) => ({ value: String(days), label: nightGap(days) }))]} onChange={choose} />
            {on ? <TimeField label={t("schedules.time")} value={schedules.night_shift_time ?? ""} onChange={(night_shift_time) => save.mutate({ night_shift_time })} /> : null}
          </div>
        )}
      </Field>
      <div className="flex min-h-control items-center justify-between gap-3">
        <p className="text-sm tabular-nums text-ink-muted">{waiting ? t("routines.run.pending") : schedules.night_shift_next ? t("routines.night.next", { when: when(schedules.night_shift_next) }) : ""}</p>
        {id != null ? <Button loading={run.isPending} disabled={waiting || running} onClick={() => run.mutate(id)}>{t("routine.runNow")}</Button> : null}
      </div>
      {run.isError ? <p role="alert" className="text-sm text-status-danger">{run.error.message}</p> : null}
      {save.isError ? <p role="alert" className="text-sm text-status-danger">{t("routines.night.failed")}</p> : null}
    </div>
  );
}

function Learned({ notes }: { notes: readonly NightNote[] }) {
  const memory = useMemory();
  const undoing = useUndoMemory();
  return (
    <>
      <ul className="flex flex-col gap-2">
        {notes.map((note) => {
          const row = note.can_undo === false ? undefined : memory.data?.rows.find((one) => one.id === note.id);
          return (
            <li key={note.id} data-testid="night-note" className="group flex items-start gap-3 text-md text-ink-secondary">
              <span className="min-w-0 flex-1 break-words">{note.text}</span>
              {note.suggested ? <span className="shrink-0 text-sm text-ink-muted">{t("routines.night.suggestion")}</span> : null}
              {row ? <Pressable aria-label={t("routines.night.undo", { note: note.text })} disabled={undoing.pending} onClick={() => undoing.undo(row, note.before ?? null)} className="focus-ring shrink-0 rounded-sm text-accent-default underline underline-offset-2 opacity-0 transition-opacity duration-fast hover:text-accent-hover focus-visible:opacity-100 group-hover:opacity-100 disabled:opacity-60">{t("saved.undo")}</Pressable> : null}
            </li>
          );
        })}
      </ul>
      {undoing.failed ? <p role="alert" className="text-sm text-status-danger">{t("routines.night.failed")}</p> : null}
    </>
  );
}

function Took({ night }: { night: NightRun }) {
  if (!night.finished) return null;
  const seconds = Math.max(1, Math.round((Date.parse(night.finished) - Date.parse(night.time)) / 1000));
  return <Fact name={t("routines.night.took")}>{seconds < 60 ? t("resources.seconds", { count: seconds }) : t("resources.minutes", { count: Math.round(seconds / 60) })}</Fact>;
}

/** One run, like any routine's: when and how it went, opening to what it did. */
function Night({ night, first, onLeave }: { night: NightRun; first: boolean; onLeave: () => void }) {
  const time = useRunTime();
  const [open, setOpen] = useState(first);
  const { notes = [], chats = [], read = 0, tidied = 0 } = night;
  const failed = night.state === "failed";
  return (
    <li data-testid="night" className="flex flex-col">
      <Pressable aria-expanded={open} onClick={() => setOpen(!open)} className="-mx-3 flex min-h-control items-center gap-3 rounded-lg px-3 text-left text-md transition-colors duration-fast hover:bg-hover">
        <span className="w-day shrink-0 tabular-nums text-ink-muted">{time(night.time, t("routines.section.today"))}</span>
        <span className={`min-w-0 flex-1 truncate ${failed ? "font-medium text-status-warning" : "text-ink-primary"}`}>{nightWord(night)}</span>
        <span className="text-ink-muted"><Turn open={open}><Icon name="chevronRight" className="h-3 w-3" /></Turn></span>
      </Pressable>
      <Reveal open={open}>
        <div className="flex flex-col gap-4 pb-4 pt-2">
          {failed && night.error ? <p className="break-words text-md text-status-warning">{night.error}</p> : null}
          {notes.length ? <Learned notes={notes} /> : null}
          <dl className="flex flex-col gap-2">
            {read ? <Fact name={t("routines.night.read")}>{t("routines.night.items", { count: read })}</Fact> : null}
            {chats.length ? (
              <Fact name={t("routines.night.chats")}>
                <ul className="flex flex-col gap-1">{chats.map((chat) => <li key={chat.session}><SessionLink session={chat.session} onLeave={onLeave}>{chat.title}</SessionLink></li>)}</ul>
              </Fact>
            ) : null}
            {tidied ? <Fact name={t("routines.night.tidied")}>{t("routines.night.notes", { count: tidied })}</Fact> : null}
            <Took night={night} />
          </dl>
        </div>
      </Reveal>
    </li>
  );
}

/** When it runs, then its runs, newest first and open: what each read, learned and tidied. */
export function Nights({ schedules, onLeave }: { schedules: ScheduleList; onLeave: () => void }) {
  const nights = schedules.nights ?? [];
  return (
    <div className="flex flex-col gap-5">
      <When schedules={schedules} />
      <section aria-label={t("routines.recent")} className="flex flex-col gap-1">
        <h3 className="font-serif text-xl text-ink-primary">{t("routines.recent")}</h3>
        {nights.length ? <ul className="flex flex-col">{nights.map((night, index) => <Night key={night.id} night={night} first={index === 0} onLeave={onLeave} />)}</ul> : <p className="text-md text-ink-muted">{t("routine.runs.none")}</p>}
      </section>
      <TextLink href="/agent/memory" className="text-md">{t("nav.memory")}</TextLink>
    </div>
  );
}

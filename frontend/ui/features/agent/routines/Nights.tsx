"use client";

import type { NightNote, NightRun, ScheduleList } from "@/ui/client/contracts.generated";
import { useDateTime } from "@/ui/client/format";
import { useMemory, useSetDefaults } from "@/ui/client/work";
import { useUndoMemory } from "@/ui/features/assistant/useUndoMemory";
import { TimeField } from "@/ui/shell/WhenFields";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { Field } from "@/ui/primitives/Field";
import { Pressable } from "@/ui/primitives/Pressable";
import { Select } from "@/ui/primitives/Select";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";
import { nightGap } from "./nightGap";

const OFF = "off";
const GAPS = [1, 2, 3, 4, 5, 6, 7] as const;

/** Off, daily or every few days, and the time it starts. */
function When({ schedules }: { schedules: ScheduleList }) {
  const when = useDateTime();
  const save = useSetDefaults();
  const on = schedules.night_shift_enabled ?? false;
  const choose = (value: string) => save.mutate(value === OFF ? { night_shift_enabled: false } : { night_shift_enabled: true, night_shift_every: Number(value) });
  return (
    <div className="flex flex-col gap-2">
      <Field label={t("routines.night.every")}>
        {({ id }) => (
          <div className="grid grid-cols-2 gap-2">
            <Select id={id} label={t("routines.night.every")} value={on ? String(schedules.night_shift_every ?? 1) : OFF} disabled={save.isPending} options={[{ value: OFF, label: t("routines.night.off") }, ...GAPS.map((days) => ({ value: String(days), label: nightGap(days) }))]} onChange={choose} />
            {on ? <TimeField label={t("schedules.time")} value={schedules.night_shift_time ?? ""} onChange={(night_shift_time) => save.mutate({ night_shift_time })} /> : null}
          </div>
        )}
      </Field>
      {schedules.night_shift_next ? <p className="text-sm tabular-nums text-ink-muted">{t("routines.night.next", { when: when(schedules.night_shift_next) })}</p> : null}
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
              {row ? <Pressable aria-label={t("routines.night.undo", { note: note.text })} disabled={undoing.pending} onClick={() => undoing.undo(row, note.before ?? null)} className="focus-ring shrink-0 rounded-sm text-accent-default underline underline-offset-2 opacity-0 transition-opacity duration-fast hover:text-accent-hover focus-visible:opacity-100 group-hover:opacity-100 disabled:opacity-60">{t("saved.undo")}</Pressable> : null}
            </li>
          );
        })}
      </ul>
      {undoing.failed ? <p role="alert" className="text-sm text-status-danger">{t("routines.night.failed")}</p> : null}
    </>
  );
}

function outcome(night: NightRun) {
  if (night.state === "failed") return night.error || t("routines.state.failed");
  return t(night.state === "running" || night.state === "paused" ? "routines.state.running" : "routine.result.nothing_new");
}

/** When it runs, then what each run noted, newest first, with Undo. */
export function Nights({ schedules }: { schedules: ScheduleList }) {
  const when = useDateTime();
  const nights = schedules.nights ?? [];
  return (
    <div className="flex flex-col gap-5">
      <When schedules={schedules} />
      {nights.length ? null : <EmptyState icon="schedules" title={t("routine.never")} />}
      <ul className="flex flex-col gap-5">
        {nights.map((night) => (
          <li key={night.id} data-testid="night" className="flex flex-col gap-2">
            <p className="text-md font-medium text-ink-primary">{when(night.time)}</p>
            {night.notes?.length ? <Learned notes={night.notes} /> : <p className={`text-md ${night.state === "failed" ? "text-status-warning" : "text-ink-muted"}`}>{outcome(night)}</p>}
          </li>
        ))}
      </ul>
      <TextLink href="/agent/memory" className="text-md">{t("nav.memory")}</TextLink>
    </div>
  );
}

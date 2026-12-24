"use client";

import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import type { RoutineRow, ScheduleRow, WakeUp } from "@/ui/client/contracts.generated";
import { isoDay } from "@/ui/client/clock";
import { useDateOnly, useRunTime } from "@/ui/client/format";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { ListRow } from "@/ui/primitives/List";
import { SearchField } from "@/ui/primitives/Page";
import { t } from "@/ui/strings";
import { runWord } from "../RoutineParts";
import { Folded, Section } from "./DaySections";
import { useCadence, useStarts } from "./useCadence";
import { pageOf, type Work } from "./useRoutineActions";

const FIRST = 12;
// Fewer than this are found by looking.
const WORTH_A_SEARCH = 8;

interface Line {
  key: string;
  of: Work;
  name: string;
  starts: string;
  end: ReactNode;
}

/** Everything there is, by name: what starts each and how its last run went. */
export function AllRoutines({ routines, wakeups, preps, items, onOpenPrep, builtIn }: { routines: readonly RoutineRow[]; wakeups: readonly WakeUp[]; preps: readonly ScheduleRow[]; items: (of: Work) => MenuItem[]; onOpenPrep: (id: number) => void; builtIn: ReactNode }) {
  const [words, setWords] = useState("");
  const starts = useStarts();
  const cadence = useCadence();
  const time = useRunTime();
  const day = useDateOnly();
  // The day is enough here; the exact time is on hover and on the routine's page.
  const ranOn = (value: string) => {
    const ago = (days: number) => { const date = new Date(); date.setDate(date.getDate() - days); return isoDay(date); };
    const on = isoDay(new Date(value));
    return on === ago(0) ? t("routines.today.word") : on === ago(1) ? t("routines.yesterday.word") : day(on);
  };
  const assistant = useAssistant();
  const router = useRouter();
  const last = (routine: RoutineRow) => {
    const run = routine.last_run;
    if (!run) return <span className="text-ink-muted">{t("routine.never")}</span>;
    return <span title={time(run.time, t("routines.section.today"))} className={run.result === "failed" ? "font-medium text-status-warning" : "text-ink-muted"}>{t("routines.last", { result: runWord(run), when: ranOn(run.time) })}</span>;
  };
  const ofRoutine = (routine: RoutineRow): Line => ({ key: `routine-${routine.id}`, of: { routine }, name: routine.name, starts: starts(routine), end: last(routine) });
  const ofPrep = (prep: ScheduleRow): Line => ({ key: `prep-${prep.id}`, of: { prep }, name: prep.title, starts: cadence(prep), end: <span className="text-ink-muted">{prep.last_run ? t("routines.last", { result: t("routines.state.done"), when: ranOn(prep.last_run) }) : t("routine.never")}</span> });
  const ofWakeUp = (wakeup: WakeUp): Line => ({ key: `wakeup-${wakeup.id}`, of: { wakeup }, name: wakeup.purpose, starts: wakeup.waits_text || (wakeup.due ? t("routines.once", { when: time(wakeup.due, t("routines.today.word")) }) : ""), end: <span className="text-ink-muted">{wakeup.chat}</span> });

  const wanted = words.trim().toLocaleLowerCase();
  const found = (lines: Line[]) => lines.filter((line) => !wanted || `${line.name} ${line.starts}`.toLocaleLowerCase().includes(wanted)).sort((a, b) => a.name.localeCompare(b.name));
  const yours = found([...routines.filter((row) => row.enabled && row.repeats !== false).map(ofRoutine), ...preps.filter((row) => row.enabled !== false).map(ofPrep)]);
  const once = found([...routines.filter((row) => row.enabled && row.repeats === false).map(ofRoutine), ...wakeups.map(ofWakeUp)]);
  const paused = found([...routines.filter((row) => !row.enabled && !row.over).map(ofRoutine), ...preps.filter((row) => row.enabled === false).map(ofPrep)]);
  const over = found(routines.filter((row) => row.over).map(ofRoutine));
  const all = routines.length + wakeups.length + preps.length;

  const open = (of: Work) => ("wakeup" in of ? assistant.openSession(of.wakeup.session) : "prep" in of ? onOpenPrep(of.prep.id as number) : router.push(pageOf(of) as string));
  const row = (line: Line) => (
    <ContextMenu key={line.key} items={items(line.of)}>
      <ListRow
        plain
        testid={"wakeup" in line.of ? "wakeup" : "prep" in line.of ? "schedule" : "routine"}
        title={line.name}
        onOpen={() => open(line.of)}
        trailing={
          <span className="flex items-center gap-3 text-md tabular-nums">
            <span title={line.starts} className="w-field-wide truncate text-ink-muted">{line.starts}</span>
            <span className="w-field truncate">{line.end}</span>
          </span>
        }
      />
    </ContextMenu>
  );
  const section = (title: string, lines: Line[]) => (lines.length ? <Section title={title} count={lines.length}><Folded key={wanted} rows={lines} first={wanted ? lines.length : FIRST}>{row}</Folded></Section> : null);
  return (
    <>
      {all >= WORTH_A_SEARCH ? <div className="px-3"><SearchField wide label={t("routines.find")} value={words} onChange={setWords} /></div> : null}
      {section(t("routines.group.yours"), yours)}
      {section(t("routines.section.once"), once)}
      {section(t("routines.section.paused"), paused)}
      {section(t("routines.section.over"), over)}
      {wanted && !yours.length && !once.length && !paused.length && !over.length ? <p className="px-3 text-md text-ink-muted">{t("routines.find.none", { words: words.trim() })}</p> : null}
      {wanted ? null : builtIn}
    </>
  );
}

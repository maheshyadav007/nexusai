"use client";

import type { ReactNode } from "react";
import type { RoutineRow, RoutineRunRow, ScheduleList, ScheduleRow, WakeUp } from "@/ui/client/contracts.generated";
import { isoDay } from "@/ui/client/clock";
import { orWords, useDateOnly, useRunTime, useTimeOnly } from "@/ui/client/format";
import { useUnreadAnswers } from "@/ui/client/sessions";
import { useSaveSchedule, useSetRoutineEnabled } from "@/ui/client/work";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { DayLine, DayLineRow, type DayPlace, type DayTone } from "@/ui/primitives/DayLine";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { NewMark } from "@/ui/primitives/NewMark";
import { Folded, Section } from "@/ui/primitives/Section";
import { Switch } from "@/ui/primitives/Switch";
import { t, type StringKey } from "@/ui/strings";
import { runWord } from "../RoutineParts";
import { scheduleSaved } from "../ScheduleForm";
import { TIME_CHECK, useBuiltIns, useBuiltInSwitch, type BuiltIn } from "./builtIns";
import { MINUTES, partOfDay, type DayItem } from "./dayView";
import { nightWord } from "./nightWord";
import { useCadence, useStarts } from "./useCadence";
import { useOpenWork, type Work } from "./useRoutineActions";

const FIRST = 12;
// Fewer than this are found by looking.
export const WORTH_A_SEARCH = 8;

interface Line {
  key: string;
  name: string;
  place: DayPlace;
  testid: string;
  /** When it starts, in full, on hover. */
  starts?: string;
  end?: ReactNode;
  mark?: ReactNode;
  note?: string;
  done?: boolean;
  off?: boolean;
  toggle?: (on: boolean) => void;
  items?: MenuItem[];
  onOpen?: () => void;
}

const ofClock = (time: string) => {
  const [hour = 0, minute = 0] = time.split(":").map(Number);
  return (hour * 60 + minute) / MINUTES;
};
const ofKey = (of: DayItem["of"]) => ("wakeup" in of ? `wakeup-${of.wakeup.id}` : "routine" in of ? `routine-${of.routine.id}` : `prep-${of.prep.id}`);
const inOrder = (a: Line, b: Line) => ("at" in a.place ? a.place.at : 2) - ("at" in b.place ? b.place.at : 2) || a.name.localeCompare(b.name);

const STATES: Partial<Record<DayItem["state"], StringKey>> = { failed: "routines.state.failed", missed: "routines.state.missed", down: "routines.state.down", asks: "routine.result.needs_you" };

/** Everything that runs by itself, on one day line (2026-12-25): what needs the person, theirs,
 *  what's paused and what comes with the app. Each group folds, and stays as it was left. */
export function RoutineList({ now, needs, next, routines, wakeups, finished, preps, schedules, words, items }: { now: number; needs: readonly DayItem[]; next: DayItem | undefined; routines: readonly RoutineRow[]; wakeups: readonly WakeUp[]; finished: readonly WakeUp[] | null; preps: readonly ScheduleRow[]; schedules: ScheduleList; words: string; items: (of: Work) => MenuItem[] }) {
  const starts = useStarts();
  const cadence = useCadence();
  const runTime = useRunTime();
  const clock = useTimeOnly();
  const day = useDateOnly();
  const open = useOpenWork();
  const enable = useSetRoutineEnabled();
  const savePrep = useSaveSchedule();
  const builtIns = useBuiltIns().rows;
  const turn = useBuiltInSwitch();
  const unread = useUnreadAnswers().data?.items ?? [];

  const part = partOfDay(now);
  const today = isoDay(new Date(now));
  const at = (value: number, said: string, tone?: DayTone): DayPlace => ({ at: value, words: said, tone: tone ?? (value < part ? "past" : "ahead") });
  const nextKey = next?.key;
  // The day is enough here; the exact time is on the routine's own page.
  const ranOn = (value: string) => {
    const on = isoDay(new Date(value));
    const before = new Date(now);
    before.setDate(before.getDate() - 1);
    return on === today ? t("routines.today.word") : on === isoDay(before) ? t("routines.yesterday.word") : day(on);
  };
  const last = (run: RoutineRunRow | null | undefined, word = run ? runWord(run) : "") => (run ? <span title={runTime(run.time, t("routines.section.today"))} className={run.result === "failed" || run.status === "failed" ? "font-medium text-status-warning" : "text-ink-muted"}>{t("routines.last", { result: word, when: ranOn(run.time) })}</span> : <span className="text-ink-muted">{t("routine.never")}</span>);
  const news = (schedule: number | null | undefined) => (schedule != null && unread.some((item) => item.routine === schedule) ? <span data-testid="routine-new"><NewMark /></span> : null);

  /** Where one on a schedule goes: its clock time when it runs daily, else the day as well. */
  const placeOf = (row: Pick<ScheduleRow, "every" | "time" | "next_run">, on: boolean, isNext: boolean): DayPlace => {
    if (row.every === "hour") return { all: t("routines.hourly"), ...(on ? {} : { tone: "paused" as const }) };
    const when = row.next_run;
    const spot = when ? partOfDay(when) : ofClock(row.time ?? "08:00");
    const plain = clock(`2000-01-01T${row.time ?? "08:00"}`);
    const said = when ? (row.every === "day" ? clock(when) : row.every === "weekdays" ? t("routines.weekdays", { time: clock(when) }) : runTime(when)) : plain;
    return at(spot, said, on ? (isNext ? "next" : undefined) : "paused");
  };
  const ofRoutine = (routine: RoutineRow): Line => {
    const row = routine.kind === "time" ? schedules.schedules.find((one) => String(one.id) === routine.ref) : undefined;
    const on = routine.enabled;
    const place: DayPlace = row ? placeOf({ ...row, next_run: routine.next_run ?? row.next_run }, on, nextKey === `routine-${routine.id}`) : { all: routine.waits_text || routine.trigger, ...(on ? {} : { tone: "paused" as const }) };
    return { key: `routine-${routine.id}`, testid: "routine", name: routine.name, starts: starts(routine), place, off: !on, done: Boolean(routine.over), end: last(routine.last_run), mark: news(row?.id), items: items({ routine }), onOpen: () => open({ routine }), ...(routine.over ? {} : { toggle: (enabled: boolean) => enable.mutate({ id: routine.id, enabled }) }) };
  };
  const ofPrep = (prep: ScheduleRow): Line => {
    const on = prep.enabled !== false;
    return { key: `prep-${prep.id}`, testid: "schedule", name: prep.title, starts: cadence(prep), place: placeOf(prep, on, nextKey === `prep-${prep.id}`), off: !on, end: prep.last_run ? <span className="text-ink-muted">{t("routines.last", { result: t("routines.state.done"), when: ranOn(prep.last_run) })}</span> : <span className="text-ink-muted">{t("routine.never")}</span>, mark: news(prep.id), items: items({ prep }), onOpen: () => open({ prep }), toggle: (enabled) => savePrep.mutate(scheduleSaved(prep, enabled)) };
  };
  const ofWakeUp = (wakeup: WakeUp): Line => {
    const when = wakeup.ran ?? wakeup.due;
    const over = wakeup.status === "done" || wakeup.status === "failed";
    const running = wakeup.status === "running" || wakeup.status === "queued";
    return {
      key: `wakeup-${wakeup.id}`,
      testid: "wakeup",
      name: wakeup.task_title || wakeup.title,
      // Its time has a place of its own, so what else starts it goes with its chat.
      ...(wakeup.chat || (wakeup.due && wakeup.waits_text) ? { starts: [wakeup.due && wakeup.waits_text ? orWords(wakeup.waits_text) : "", wakeup.chat].filter(Boolean).join(" · ") } : {}),
      place: when ? at(partOfDay(when), runTime(when), over ? "past" : nextKey === `wakeup-${wakeup.id}` ? "next" : "ahead") : { all: wakeup.waits_text ?? "" },
      done: over,
      end: <span className="text-ink-muted">{t(over ? (wakeup.status === "failed" ? "routines.state.failed" : "routines.state.done") : running ? "routines.state.running" : "routines.once.word")}</span>,
      items: items({ wakeup }),
      onOpen: () => open({ wakeup }),
    };
  };
  const ofNeed = (item: DayItem): Line => ({
    key: `need-${item.key}`,
    testid: "wakeup" in item.of ? "wakeup-row" : "routine-row",
    name: item.name,
    place: item.at ? at(partOfDay(item.at), runTime(item.at), "problem") : { all: item.waits },
    end: <span className="font-medium text-status-warning">{t(STATES[item.state] ?? "routine.result.needs_you")}</span>,
    ...(item.reason ? { note: item.reason } : {}),
    items: items(item.of),
    onOpen: () => open(item.of),
  });

  const ofBuiltIn = (row: BuiltIn): Line => {
    const { enabled, last: ran, pipeline } = row;
    const night = row.nights?.[0];
    const said = night ? { word: row.waiting ? t("routines.run.pending") : nightWord(night), when: night.time, bad: night.state === "failed" } : pipeline?.last_run ? { word: t("routines.state.done"), when: pipeline.last_run, bad: false } : null;
    return {
      key: `built-${row.key}`,
      testid: row.testid,
      name: row.name,
      starts: pipeline?.message ?? row.about,
      place: row.time ? at(ofClock(row.time), row.nights && (schedules.night_shift_every ?? 1) > 1 ? row.starts : clock(`2000-01-01T${row.time}`), enabled ? undefined : "paused") : { all: row.starts, ...(enabled ? {} : { tone: "paused" as const }) },
      off: !enabled,
      end: said ? <span className={said.bad ? "font-medium text-status-warning" : "text-ink-muted"}>{t("routines.last", { result: said.word, when: pipeline ? clock(said.when) : ranOn(said.when) })}</span> : row.key === TIME_CHECK ? null : last(ran),
      mark: news(row.schedule),
      items: items({ builtIn: row }),
      onOpen: () => open({ builtIn: row }),
      ...(row.available ? { toggle: (on: boolean) => turn(row, on) } : {}),
    };
  };

  const wanted = words.trim().toLocaleLowerCase();
  const found = (rows: Line[]) => rows.filter((line) => !wanted || `${line.name} ${line.starts ?? ""} ${"all" in line.place ? line.place.all : line.place.words}`.toLocaleLowerCase().includes(wanted));
  const asks = found(needs.map(ofNeed));
  // One that ran late or failed is above, with what it needs.
  const above = new Set(needs.map((item) => ofKey(item.of)));
  const going = [...routines.filter((row) => row.enabled && !row.over && !above.has(ofKey({ routine: row }))).map(ofRoutine), ...preps.filter((row) => row.enabled !== false && !above.has(ofKey({ prep: row }))).map(ofPrep), ...wakeups.filter((one) => !above.has(ofKey({ wakeup: one }))).map(ofWakeUp)];
  // Today's finished ones sit at the time they ran; older ones follow.
  const ranToday = (one: WakeUp) => new Date(one.ran ?? one.due ?? 0).toDateString() === new Date(now).toDateString();
  const doneToday = finished?.filter(ranToday).map(ofWakeUp) ?? [];
  const older = finished ? [...finished.filter((one) => !ranToday(one)).map(ofWakeUp), ...routines.filter((row) => row.over).map(ofRoutine)] : [];
  const yours = found([...[...going, ...doneToday].sort(inOrder), ...older]);
  // Paused is paused, whoever made it. Mail with no account isn't: there's nothing to resume.
  const stopped = (row: BuiltIn) => !row.enabled && row.available;
  const paused = found([...routines.filter((row) => !row.enabled && !row.over).map(ofRoutine), ...preps.filter((row) => row.enabled === false).map(ofPrep), ...builtIns.filter(stopped).map(ofBuiltIn)].sort(inOrder));
  const own = found(builtIns.filter((row) => !stopped(row)).map(ofBuiltIn).sort(inOrder));

  const row = (line: Line) => (
    <ContextMenu key={line.key} items={line.items ?? []}>
      <DayLineRow
        name={line.name}
        title={[line.name, line.starts].filter(Boolean).join("\n")}
        testid={line.testid}
        state={line.done ? "done" : line.off ? "paused" : "on"}
        done={line.done ?? false}
        quiet={line.off ?? false}
        place={line.place}
        end={line.end}
        mark={line.mark}
        note={line.note}
        onOpen={line.onOpen}
        {...(line.toggle ? { control: <Switch label={line.name} hideLabel checked={!line.off} onChange={line.toggle} /> } : {})}
      />
    </ContextMenu>
  );
  // While looking for one, nothing is folded away.
  const section = (id: string, title: string, rows: Line[], mark?: ReactNode) => (rows.length ? <Section title={title} count={rows.length} mark={mark} {...(wanted ? {} : { fold: `routines.${id}` })}><Folded key={wanted} rows={rows} first={wanted ? rows.length : FIRST}>{row}</Folded></Section> : null);
  const fresh = builtIns.some((row) => news(row.schedule)) ? <NewMark /> : null;
  const said = (value: number) => clock(`2000-01-01T${String(value).padStart(2, "0")}:00`);
  const noon = said(12);
  return (
    <DayLine now={part} nowLabel={t("routines.now")} hours={[{ at: 0.25, label: said(6) }, { at: 0.5, label: noon.startsWith("12") && /[a-z]/i.test(noon) ? t("routines.noon") : noon }, { at: 0.75, label: said(18) }]}>
      {section("needs", t("routines.section.needs"), asks)}
      {section("yours", t("routines.group.yours"), yours)}
      {section("paused", t("routines.section.paused"), paused)}
      {section("builtIn", t("routines.section.builtIn"), own, fresh)}
      {wanted && !asks.length && !yours.length && !paused.length && !own.length ? <p className="px-3 text-md text-ink-muted">{t("routines.find.none", { words: words.trim() })}</p> : null}
    </DayLine>
  );
}

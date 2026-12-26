"use client";

import { useRouter } from "next/navigation";
import type { ReactNode } from "react";
import type { BuiltInRoutine, RoutineRow, RoutineRunRow, ScheduleList, ScheduleRow, Trigger, WakeUp } from "@/ui/client/contracts.generated";
import { isoDay } from "@/ui/client/clock";
import { useDateOnly, useRunTime, useTimeOnly } from "@/ui/client/format";
import { useUnreadAnswers } from "@/ui/client/sessions";
import { usePausePipeline, usePipelines, useRunSchedule, useSaveSchedule, useSaveTrigger, useSetBuiltIn, useSetDefaults, useSetRoutineEnabled } from "@/ui/client/work";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { DayLine, DayLineRow, type DayPlace, type DayTone } from "@/ui/primitives/DayLine";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { NewMark } from "@/ui/primitives/NewMark";
import { Pressable } from "@/ui/primitives/Pressable";
import { Folded, Section } from "@/ui/primitives/Section";
import { Switch } from "@/ui/primitives/Switch";
import { useToast } from "@/ui/primitives/Toast";
import { t, type StringKey } from "@/ui/strings";
import { runWord } from "../RoutineParts";
import { scheduleSaved } from "../ScheduleForm";
import { triggerSaved } from "../TriggerForm";
import { MINUTES, partOfDay, type DayItem } from "./dayView";
import { nightGap } from "./nightGap";
import { nightWord } from "./nightWord";
import { useOpenItem } from "./useOpenItem";
import { useCadence, useStarts } from "./useCadence";
import { pageOf, type Work } from "./useRoutineActions";

const FIRST = 12;
// Fewer than this are found by looking.
export const WORTH_A_SEARCH = 8;
// The trigger behind the built-in that reads new mail: one switch, so one row.
const NEW_MAIL = "mail-received";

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
const ofKey = (of: Work) => ("wakeup" in of ? `wakeup-${of.wakeup.id}` : "routine" in of ? `routine-${of.routine.id}` : `prep-${of.prep.id}`);
const inOrder = (a: Line, b: Line) => ("at" in a.place ? a.place.at : 2) - ("at" in b.place ? b.place.at : 2) || a.name.localeCompare(b.name);

const STATES: Partial<Record<DayItem["state"], StringKey>> = { failed: "routines.state.failed", missed: "routines.state.missed", down: "routines.state.down", asks: "routine.result.needs_you" };

/** Everything that runs by itself, on one day line (2026-12-25): what needs the person, theirs,
 *  what's paused and what comes with the app. Each group folds, and stays as it was left. */
export function RoutineList({ now, needs, next, routines, wakeups, finished, preps, schedules, triggers, words, items, onOpenPrep, onOpenTrigger, onOpenNights }: { now: number; needs: readonly DayItem[]; next: DayItem | undefined; routines: readonly RoutineRow[]; wakeups: readonly WakeUp[]; finished: readonly WakeUp[] | null; preps: readonly ScheduleRow[]; schedules: ScheduleList; triggers: readonly Trigger[]; words: string; items: (of: Work) => MenuItem[]; onOpenPrep: (id: number) => void; onOpenTrigger: (id: string) => void; onOpenNights: () => void }) {
  const starts = useStarts();
  const cadence = useCadence();
  const runTime = useRunTime();
  const clock = useTimeOnly();
  const day = useDateOnly();
  const router = useRouter();
  const assistant = useAssistant();
  const openItem = useOpenItem(onOpenPrep);
  const enable = useSetRoutineEnabled();
  const savePrep = useSaveSchedule();
  const saveTrigger = useSaveTrigger();
  const builtIn = useSetBuiltIn();
  const defaults = useSetDefaults();
  const runNow = useRunSchedule();
  const toast = useToast();
  const pipelines = usePipelines().data?.pipelines ?? [];
  const pause = usePausePipeline();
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
  const news = (routine: number | null | undefined) => {
    const found = routine == null ? undefined : unread.find((item) => item.routine === routine);
    return found ? <Pressable data-testid="routine-new" onClick={() => assistant.openSession(found.session)} className="rounded-sm"><NewMark /></Pressable> : null;
  };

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
    return { key: `routine-${routine.id}`, testid: "routine", name: routine.name, starts: starts(routine), place, off: !on, done: Boolean(routine.over), end: last(routine.last_run), items: items({ routine }), onOpen: () => router.push(pageOf({ routine }) as string), ...(routine.over ? {} : { toggle: (enabled: boolean) => enable.mutate({ id: routine.id, enabled }) }) };
  };
  const ofPrep = (prep: ScheduleRow): Line => {
    const on = prep.enabled !== false;
    return { key: `prep-${prep.id}`, testid: "schedule", name: prep.title, starts: cadence(prep), place: placeOf(prep, on, nextKey === `prep-${prep.id}`), off: !on, end: prep.last_run ? <span className="text-ink-muted">{t("routines.last", { result: t("routines.state.done"), when: ranOn(prep.last_run) })}</span> : <span className="text-ink-muted">{t("routine.never")}</span>, items: items({ prep }), onOpen: () => onOpenPrep(prep.id as number), toggle: (enabled) => savePrep.mutate(scheduleSaved(prep, enabled)) };
  };
  const ofWakeUp = (wakeup: WakeUp): Line => {
    const when = wakeup.ran ?? wakeup.due;
    const over = wakeup.status === "done" || wakeup.status === "failed";
    const running = wakeup.status === "running" || wakeup.status === "queued";
    return {
      key: `wakeup-${wakeup.id}`,
      testid: "wakeup",
      name: wakeup.purpose,
      ...(wakeup.chat ? { starts: wakeup.chat } : {}),
      place: when ? at(partOfDay(when), runTime(when), over ? "past" : nextKey === `wakeup-${wakeup.id}` ? "next" : "ahead") : { all: wakeup.waits_text ?? "" },
      done: over,
      end: <span className="text-ink-muted">{t(over ? (wakeup.status === "failed" ? "routines.state.failed" : "routines.state.done") : running ? "routines.state.running" : "routines.once.word")}</span>,
      items: items({ wakeup }),
      onOpen: () => assistant.openSession(wakeup.session),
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
    onOpen: () => openItem(item),
  });

  const mailTrigger = triggers.find((one) => one.id === NEW_MAIL);
  const ofBuiltIn = (routine: BuiltInRoutine): Line => ({
    key: `built-${routine.name}`,
    testid: "built-in-routine",
    name: routine.title,
    starts: routine.description,
    place: routine.time ? placeOf({ every: "day", time: routine.time, next_run: routine.next_run ?? null }, routine.enabled, false) : { all: t("routines.wait.mail"), ...(routine.enabled ? {} : { tone: "paused" as const }) },
    off: !routine.enabled,
    end: last(routine.last_run),
    mark: news(routine.routine),
    toggle: (enabled) => builtIn.mutate({ name: routine.name, enabled }),
    ...(!routine.time && mailTrigger ? { onOpen: () => onOpenTrigger(NEW_MAIL) } : {}),
  });
  const night = schedules.nights?.[0];
  const nightAt = schedules.night_shift_time ? clock(`2000-01-01T${schedules.night_shift_time}`) : "";
  const nightWhen = (schedules.night_shift_every ?? 1) > 1 ? `${nightGap(schedules.night_shift_every ?? 1)}, ${nightAt}` : nightAt;
  const nightId = schedules.night_shift_id;
  const nightOn = schedules.night_shift_enabled ?? false;
  const told = { onError: (error: Error) => toast({ title: error.message, tone: "danger" as const }) };
  const nightItems: MenuItem[] = [
    ...(nightId != null ? [{ id: "run", label: t("routine.runNow"), icon: "play" as const, onSelect: () => runNow.mutate(nightId, told) }] : []),
    { id: "pause", label: t(nightOn ? "routines.menu.pause" : "routines.menu.resume"), icon: nightOn ? "pause" : "play", onSelect: () => defaults.mutate({ night_shift_enabled: !nightOn }, told) },
  ];
  const lines: Line[] = [
    ...(schedules.night_shift_time ? [{
      key: "night", testid: "night-shift", name: schedules.night_shift_name ?? "", starts: t("routines.night.about"), place: at(ofClock(schedules.night_shift_time), nightWhen, schedules.night_shift_enabled ? undefined : "paused"), off: !schedules.night_shift_enabled,
      end: night ? <span className={night.state === "failed" ? "font-medium text-status-warning" : "text-ink-muted"}>{t("routines.last", { result: schedules.night_shift_waiting ? t("routines.run.pending") : nightWord(night), when: ranOn(night.time) })}</span> : <span className="text-ink-muted">{t("routine.never")}</span>,
      toggle: (on: boolean) => defaults.mutate({ night_shift_enabled: on }), onOpen: onOpenNights, items: nightItems,
    }] : []),
    ...(schedules.built_in ?? []).map(ofBuiltIn),
    ...triggers.filter((one) => one.id !== NEW_MAIL || !(schedules.built_in ?? []).some((routine) => !routine.time)).map((one): Line => { const on = one.enabled ?? true; return { key: `trigger-${one.id}`, testid: "trigger", name: one.title, place: { all: t("routines.wait.mail"), ...(on ? {} : { tone: "paused" as const }) }, off: !on, toggle: (enabled) => saveTrigger.mutate(triggerSaved(one, enabled)), onOpen: () => onOpenTrigger(one.id as string) }; }),
    ...pipelines.map((row): Line => { const on = row.state !== "stopped"; return { key: `pipeline-${row.id}`, testid: "pipeline", name: row.title, ...(row.message ? { starts: row.message } : {}), place: { all: row.cadence, ...(on ? {} : { tone: "paused" as const }) }, off: !on, end: <span className="text-ink-muted">{row.last_run ? t("routines.last", { result: t("routines.state.done"), when: clock(row.last_run) }) : t("routine.never")}</span>, ...(row.available ? { toggle: (enabled: boolean) => pause.mutate({ id: row.id, paused: !enabled }) } : {}) }; }),
    { key: "time-check", testid: "time-check", name: t("schedules.timeCheck"), place: { all: t("routines.always"), ...(schedules.time_check_enabled ? {} : { tone: "paused" as const }) }, off: !schedules.time_check_enabled, toggle: (on) => defaults.mutate({ time_check_enabled: on }) },
  ];

  const wanted = words.trim().toLocaleLowerCase();
  const found = (rows: Line[]) => rows.filter((line) => !wanted || `${line.name} ${line.starts ?? ""} ${"all" in line.place ? line.place.all : line.place.words}`.toLocaleLowerCase().includes(wanted));
  const asks = found(needs.map(ofNeed));
  // One that ran late or failed is above, with what it needs.
  const above = new Set(needs.map((item) => ofKey(item.of)));
  const open = [...routines.filter((row) => row.enabled && !row.over && !above.has(ofKey({ routine: row }))).map(ofRoutine), ...preps.filter((row) => row.enabled !== false && !above.has(ofKey({ prep: row }))).map(ofPrep), ...wakeups.filter((one) => !above.has(ofKey({ wakeup: one }))).map(ofWakeUp)];
  // Today's finished ones sit at the time they ran; older ones follow.
  const ranToday = (one: WakeUp) => new Date(one.ran ?? one.due ?? 0).toDateString() === new Date(now).toDateString();
  const doneToday = finished?.filter(ranToday).map(ofWakeUp) ?? [];
  const older = finished ? [...finished.filter((one) => !ranToday(one)).map(ofWakeUp), ...routines.filter((row) => row.over).map(ofRoutine)] : [];
  const yours = found([...[...open, ...doneToday].sort(inOrder), ...older]);
  const paused = found([...routines.filter((row) => !row.enabled && !row.over).map(ofRoutine), ...preps.filter((row) => row.enabled === false).map(ofPrep)].sort(inOrder));
  const own = found(lines.sort(inOrder));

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
  const fresh = (schedules.built_in ?? []).some((routine) => news(routine.routine)) ? <NewMark /> : null;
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

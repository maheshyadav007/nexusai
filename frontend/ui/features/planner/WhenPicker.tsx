"use client";

import { useId, type ReactNode } from "react";
import { useTimeOnly } from "@/ui/client/format";
import { addDays, NO_DATE, repeatChoice, ringsAt, withDay, withRepeat, withTime, type RepeatChoice, type When } from "@/ui/client/todos";
import { Icon } from "@/ui/icons";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input } from "@/ui/primitives/Input";
import { Month } from "@/ui/primitives/Month";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { Select } from "@/ui/primitives/Select";
import { t, tn, type StringKey } from "@/ui/strings";
import { repeatText } from "./repeatText";
import { useDayWord } from "./words";

const REPEATS: readonly RepeatChoice[] = ["none", "day", "weekdays", "week", "month", "year", "days", "interval"];
const EVERY = [15, 30, 60, 120, 180, 240];
const EARLY = [0, 5, 10, 15, 30, 60, 120, 1440, 2880, 10080];
const HOUR = 60;
const DAY = 24 * HOUR;
const WEEK = [0, 1, 2, 3, 4, 5, 6] as const;

const earlyWord = (minutes: number) => (minutes === 0 ? t("todo.remind.0") : minutes % DAY === 0 ? tn("todo.remind.day", minutes / DAY) : minutes % HOUR === 0 ? tn("todo.remind.hour", minutes / HOUR) : t("todo.remind.minutes", { count: minutes }));
const everyWord = (minutes: number) => (minutes === HOUR ? t("todo.repeat.hour") : minutes % HOUR === 0 ? t("todo.repeat.hours", { count: minutes / HOUR }) : t("todo.repeat.minutes", { count: minutes }));
/** One the person or Posty set by other means is in the list too, so opening it never changes it. */
const withOwn = (choices: readonly number[], own: number) => (choices.includes(own) ? choices : [...choices, own].sort((a, b) => a - b));

/** What's chosen, in words: "Tue 29 Dec, 5:00 PM", its repeat, and when it reminds if that's earlier. */
export function WhenWords({ when, today }: { when: When; today: string }) {
  const dayWord = useDayWord(today);
  const clock = useTimeOnly();
  const rings = ringsAt(when);
  if (!when.due) return <>{t("todo.day.none")}</>;
  return (
    <>
      <span>{[dayWord(when.due, true), when.time ? clock(`${when.due}T${when.time}`) : ""].filter(Boolean).join(", ")}</span>
      {when.repeat === "none" ? null : <span className="flex items-center gap-2 font-normal text-ink-muted"><Icon name="repeat" className="h-4 w-4" />{repeatText(when, dayWord)}</span>}
      {rings ? <span className="flex items-center gap-2 font-normal text-ink-muted"><Icon name="notifications" className="h-4 w-4" /><span className="sr-only">{t("todo.remind")}</span>{earlyWord(when.early_minutes)}</span> : null}
    </>
  );
}

function Quick({ label, detail, picked, onPick }: { label: string; detail?: string; picked: boolean; onPick: () => void }) {
  return (
    <Pressable aria-pressed={picked} onClick={onPick} className={`flex h-control items-center justify-between gap-2 rounded-md px-2 text-md text-ink-primary transition-colors duration-fast hover:bg-hover ${picked ? "bg-selected" : ""}`}>
      <span className="truncate">{label}</span>
      {detail ? <span aria-hidden className="text-ink-muted">{detail}</span> : null}
    </Pressable>
  );
}

function Line({ label, children }: { label: string; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div className="flex items-center gap-3">
      <label htmlFor={id} className="w-stamp shrink-0 text-md text-ink-muted">{label}</label>
      <span className="min-w-0 flex-1">{children(id)}</span>
    </div>
  );
}

/** A day in one click, then a time, a repeat and an earlier reminder. Nothing is hidden behind
 *  another screen, and what a choice needs (a time to repeat at) is filled in where it shows. */
export function WhenPicker({ value, now, trigger, open, onOpenChange, onChange }: { value: When; now: string; trigger: ReactNode; open: boolean; onOpenChange: (open: boolean) => void; onChange: (when: When) => void }) {
  const today = now.slice(0, 10);
  const weekday = new Intl.DateTimeFormat(undefined, { weekday: "short" });
  const monday = addDays(today, 7 - ((new Date(`${today}T12:00`).getDay() + 6) % 7));
  const quick: readonly { key: StringKey; day: string | null }[] = [{ key: "todo.day.today", day: today }, { key: "todo.day.tomorrow", day: addDays(today, 1) }, { key: "todo.day.week", day: monday }, { key: "todo.day.none", day: null }];
  const choice = repeatChoice(value);
  const days: readonly number[] = value.days ?? [];
  const flip = (day: number) => {
    const next = days.includes(day) ? days.filter((one) => one !== day) : [...days, day].sort((a, b) => a - b);
    if (next.length || choice === "interval") onChange({ ...value, days: next.length ? (next as NonNullable<When["days"]>) : null });
  };
  return (
    <Popover label={t("todo.when")} trigger={trigger} align="start" open={open} onOpenChange={onOpenChange}>
      <div className="-m-2 flex flex-col gap-3">
        <div className="grid grid-cols-2 gap-1">
          {quick.map(({ key, day }) => <Quick key={key} label={t(key)} {...(day ? { detail: weekday.format(new Date(`${day}T12:00`)) } : {})} picked={day === value.due} onPick={() => onChange(day ? withDay(value, day) : NO_DATE)} />)}
        </div>
        <Month value={value.due} today={today} previous={t("todo.month.previous")} next={t("todo.month.next")} onPick={(day) => onChange(withDay(value, day))} />
        <div className="flex flex-col gap-1 px-2">
          <Line label={t("todo.time")}>{(id) => (
            <span className="flex items-center gap-1">
              <Input id={id} type="time" value={value.time ?? ""} onChange={(event) => (event.target.value || !value.time ? onChange(withTime(value, event.target.value || null, now)) : undefined)} />
              {value.time ? <IconButton icon="close" label={t("todo.time.clear")} tooltip={false} onClick={() => onChange(withTime(value, null, now))} /> : null}
            </span>
          )}</Line>
          <Line label={t("todo.repeat")}>{(id) => <Select id={id} value={choice} options={REPEATS.map((one) => ({ value: one, label: t(`todo.repeat.${one}`) }))} onChange={(next) => onChange(withRepeat(value, next as RepeatChoice, today))} />}</Line>
          {choice === "interval" ? <Line label={t("todo.repeat.every")}>{(id) => <Select id={id} value={String(value.every_minutes)} options={withOwn(EVERY, value.every_minutes ?? HOUR).map((one) => ({ value: String(one), label: everyWord(one) }))} onChange={(next) => onChange({ ...value, every_minutes: Number(next) })} />}</Line> : null}
          {choice === "days" || choice === "interval" ? (
            <div role="group" aria-label={t("todo.repeat.on")} className="grid grid-cols-7 gap-1 py-1">
              {WEEK.map((day) => <Pressable key={day} aria-pressed={days.includes(day)} onClick={() => flip(day)} className={`h-control truncate rounded-md text-center text-sm transition-colors duration-fast hover:bg-hover ${days.includes(day) ? "bg-selected font-medium text-ink-primary" : "text-ink-muted"}`}>{t(`reminders.day.${day}`)}</Pressable>)}
            </div>
          ) : null}
          {choice === "none" ? null : <Line label={t("todo.repeat.until")}>{(id) => <Input id={id} type="date" min={value.due ?? today} value={value.until ?? ""} onChange={(event) => onChange({ ...value, until: event.target.value || null })} />}</Line>}
          {value.time ? <Line label={t("todo.remind")}>{(id) => <Select id={id} value={String(value.early_minutes)} options={withOwn(EARLY, value.early_minutes).map((one) => ({ value: String(one), label: earlyWord(one) }))} onChange={(next) => onChange({ ...value, early_minutes: Number(next) })} />}</Line> : null}
        </div>
      </div>
    </Popover>
  );
}

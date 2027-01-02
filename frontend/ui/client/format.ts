"use client";

import { t } from "@/ui/strings";
import { useSettings } from "./settings";

const DATE_ORDER: Readonly<Record<string, string>> = { "day-month": "en-GB", "month-day": "en-US", iso: "sv-SE" };

const AGO_STEPS: readonly [Intl.RelativeTimeFormatUnit, number][] = [
  ["minute", 60],
  ["hour", 3600],
  ["day", 86400],
  ["week", 604800],
];

/** "2 hours ago", and after a month just the date. */
/** A running time as m:ss, such as 0:42 or 12:05. */
export const clockText = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.max(0, Math.floor(seconds)) % 60).padStart(2, "0")}`;

export function useRelativeTime(): (value: string) => string {
  const short = useShortDate();
  const words = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
  return (value) => {
    const seconds = (new Date(value).getTime() - Date.now()) / 1000;
    if (Number.isNaN(seconds)) return value;
    if (Math.abs(seconds) < AGO_STEPS[0]![1]) return words.format(0, "minute");
    const size = Math.abs(seconds);
    if (size >= 4 * AGO_STEPS[3]![1]) return short(value);
    const [unit, length] = [...AGO_STEPS].reverse().find(([, step]) => size >= step) ?? AGO_STEPS[0]!;
    return words.format(Math.round(seconds / length), unit);
  };
}

/** Today's mail shows its time, and older mail its date, like every mail app. */
export function useShortDate(): (value: string) => string {
  const { data } = useSettings();
  const locale = DATE_ORDER[data?.date_format ?? "system"];
  const time = data?.time_format ?? "system";
  const clock = new Intl.DateTimeFormat(locale, { timeStyle: "short", ...(time === "system" ? {} : { hour12: time === "12" }) });
  const day = new Intl.DateTimeFormat(locale, { month: "short", day: "numeric" });
  const year = new Intl.DateTimeFormat(locale, { dateStyle: "medium" });
  return (value) => {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    const now = new Date();
    if (date.toDateString() === now.toDateString()) return clock.format(date);
    return date.getFullYear() === now.getFullYear() ? day.format(date) : year.format(date);
  };
}

/** When a file came: its time today, "Yesterday", the weekday this week, and its date before that. */
export function useRecentDate(): (value: string) => string {
  const { data } = useSettings();
  const short = useShortDate();
  const locale = DATE_ORDER[data?.date_format ?? "system"];
  const weekday = new Intl.DateTimeFormat(locale, { weekday: "short" });
  const words = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  return (value) => {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    const now = new Date();
    const before = (days: number) => new Date(now.getFullYear(), now.getMonth(), now.getDate() - days).toDateString();
    if (date.toDateString() === before(1)) {
      const said = words.format(-1, "day");
      return said.charAt(0).toLocaleUpperCase(locale) + said.slice(1);
    }
    for (let days = 2; days <= 6; days += 1) if (date.toDateString() === before(days)) return weekday.format(date);
    return short(value);
  };
}

/** When something is set for or happened: "14:30" today, "Thu 09:00" in the week ahead, and
 *  "Sat 19 Dec, 09:00" beyond it or before today. On the same day as `beside`, just the time. */
export function useWhen(): (value: string, beside?: string) => string {
  const { data } = useSettings();
  const locale = DATE_ORDER[data?.date_format ?? "system"];
  const time = data?.time_format ?? "system";
  const clock = new Intl.DateTimeFormat(locale, { timeStyle: "short", ...(time === "system" ? {} : { hour12: time === "12" }) });
  const weekday = new Intl.DateTimeFormat(locale, { weekday: "short" });
  const day = new Intl.DateTimeFormat(locale, { month: "short", day: "numeric" });
  const year = new Intl.DateTimeFormat(locale, { dateStyle: "medium" });
  return (value, beside) => {
    const date = new Date(value);
    const now = new Date();
    if (date.toDateString() === (beside ? new Date(beside) : now).toDateString()) return clock.format(date);
    // A week from today has today's weekday, so it needs its date.
    const week = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 7);
    if (date > now && date < week) return `${weekday.format(date)} ${clock.format(date)}`;
    return `${weekday.format(date)} ${(date.getFullYear() === now.getFullYear() ? day : year).format(date)}, ${clock.format(date)}`;
  };
}

/** A run's time in a narrow column: "10:00 AM" today, "Fri 9:00 AM" within a week either way, and
 *  "Jan 28, 9:00 AM" beyond it. `today` puts the word before today's time. */
export function useRunTime(): (value: string, today?: string) => string {
  const { data } = useSettings();
  const locale = DATE_ORDER[data?.date_format ?? "system"];
  const time = data?.time_format ?? "system";
  const clock = new Intl.DateTimeFormat(locale, { timeStyle: "short", ...(time === "system" ? {} : { hour12: time === "12" }) });
  const weekday = new Intl.DateTimeFormat(locale, { weekday: "short" });
  const day = new Intl.DateTimeFormat(locale, { month: "short", day: "numeric" });
  return (value, today) => {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    const now = new Date();
    const at = clock.format(date);
    if (date.toDateString() === now.toDateString()) return today ? `${today} ${at}` : at;
    // A week from today has today's weekday, so it needs its date.
    const from = (days: number) => new Date(now.getFullYear(), now.getMonth(), now.getDate() + days);
    return date >= from(-6) && date < from(7) ? `${weekday.format(date)} ${at}` : `${day.format(date)}, ${at}`;
  };
}

/** An hour of the day on a scale: "6 AM", or "06:00" on a 24-hour clock. */
export function useHour(): (hour: number) => string {
  const { data } = useSettings();
  const locale = DATE_ORDER[data?.date_format ?? "system"];
  const time = data?.time_format ?? "system";
  const chosen = time === "system" ? {} : { hour12: time === "12" };
  const short = new Intl.DateTimeFormat(locale, { hour: "numeric", ...chosen });
  const full = new Intl.DateTimeFormat(locale, { timeStyle: "short", ...chosen });
  const twelve = short.resolvedOptions().hour12;
  return (hour) => (twelve ? short : full).format(new Date(2000, 0, 1, hour % 24));
}

/** Just the time, for a message in today's conversation. */
export function useTimeOnly(): (value: string) => string {
  const { data } = useSettings();
  const time = data?.time_format ?? "system";
  const formatter = new Intl.DateTimeFormat(undefined, { timeStyle: "short", ...(time === "system" ? {} : { hour12: time === "12" }) });
  return (value) => {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "" : formatter.format(date);
  };
}

/** A day with no time attached, like a task's due date. It's read as local, not UTC. Another year's
 *  says its year, unless there's no room for it (`bare`). */
export function useDateOnly({ bare = false }: { bare?: boolean } = {}): (value: string) => string {
  const { data } = useSettings();
  const locale = DATE_ORDER[data?.date_format ?? "system"];
  const near = new Intl.DateTimeFormat(locale, { month: "short", day: "numeric" });
  const far = new Intl.DateTimeFormat(locale, { dateStyle: "medium" });
  return (value) => {
    const date = new Date(`${value}T00:00`);
    if (Number.isNaN(date.getTime())) return value;
    return bare || date.getFullYear() === new Date().getFullYear() ? near.format(date) : far.format(date);
  };
}

/** Dates and times in the person's chosen format. */
export function useDateTime(timezone?: string | null): (value: string) => string {
  const { data } = useSettings();
  const locale = DATE_ORDER[data?.date_format ?? "system"];
  const time = data?.time_format ?? "system";
  const formatter = new Intl.DateTimeFormat(locale, {
    dateStyle: "medium",
    timeStyle: "short",
    ...(timezone ? { timeZone: timezone } : {}),
    ...(time === "system" ? {} : { hour12: time === "12" }),
  });
  return (value) => {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? value : formatter.format(date);
  };
}

const lowerFirst = (words: string) => words.charAt(0).toLowerCase() + words.slice(1);

/** What starts a wake-up: its time, what it waits for, or both, whichever comes first. `when` is its
 *  time already in words, empty without one. */
export const startWords = (when: string, waits: string) => (when && waits ? t("wakeup.either", { when, what: lowerFirst(waits) }) : when || waits);
/** For a row that shows the time apart: "or mail from Ana". */
export const orWords = (waits: string) => t("wakeup.or", { what: lowerFirst(waits) });

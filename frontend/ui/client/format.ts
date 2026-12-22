"use client";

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

/** A day with no time attached, like a task's due date. It's read as local, not UTC. */
export function useDateOnly(): (value: string) => string {
  const { data } = useSettings();
  const locale = DATE_ORDER[data?.date_format ?? "system"];
  const near = new Intl.DateTimeFormat(locale, { month: "short", day: "numeric" });
  const far = new Intl.DateTimeFormat(locale, { dateStyle: "medium" });
  return (value) => {
    const date = new Date(`${value}T00:00`);
    if (Number.isNaN(date.getTime())) return value;
    return date.getFullYear() === new Date().getFullYear() ? near.format(date) : far.format(date);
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

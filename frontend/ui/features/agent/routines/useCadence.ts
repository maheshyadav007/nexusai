"use client";

import type { RoutineRow, Schedule } from "@/ui/client/contracts.generated";
import { useDateOnly, useTimeOnly } from "@/ui/client/format";
import { useSchedules } from "@/ui/client/work";
import { t } from "@/ui/strings";

export const LAST_DAY = 31;
export const DEFAULT_TIME = "08:00";
export const WEEKDAYS = ["schedules.day.0", "schedules.day.1", "schedules.day.2", "schedules.day.3", "schedules.day.4", "schedules.day.5", "schedules.day.6"] as const;
export const monthName = (month: number) => new Intl.DateTimeFormat(undefined, { month: "long" }).format(new Date(2000, month - 1, 1));
/** Two zones that read the same clock, summer and winter: one place can have two names, and the
 *  browser and the app may each know the other (Asia/Calcutta, Asia/Kolkata). */
export function sameClock(one: string, other: string): boolean {
  const year = new Date().getUTCFullYear();
  const read = (timeZone: string, month: number) => new Date(Date.UTC(year, month, 1)).toLocaleString("en-US", { timeZone });
  return one === other || [0, 6].every((month) => read(one, month) === read(other, month));
}
const HERE = Intl.DateTimeFormat().resolvedOptions().timeZone;

type Cadence = Pick<Schedule, "every" | "time" | "weekday" | "date" | "month_day" | "month" | "until" | "timezone">;

/** "Every Friday at 5:00 PM", in the person's own time format, naming the place whose clock it
 *  follows when that isn't this one. */
export function useCadence() {
  const clock = useTimeOnly();
  const day = useDateOnly();
  const when = (row: Cadence) => {
    const time = row.time ?? DEFAULT_TIME;
    const at = clock(`2000-01-01T${time}`);
    const monthDay = row.month_day ?? 1;
    switch (row.every) {
      case "once":
        return row.date ? t("schedules.cadence.once", { date: day(row.date), time: at }) : t("schedules.cadence.onceNoDate", { time: at });
      case "hour":
        return t("schedules.cadence.hour", { minute: time.slice(3) });
      case "weekdays":
        return t("schedules.cadence.weekdays", { time: at });
      case "week":
        return t("schedules.cadence.week", { day: t(WEEKDAYS[row.weekday ?? 0] ?? "schedules.day.0"), time: at });
      case "month":
        return monthDay === LAST_DAY ? t("schedules.cadence.monthLast", { time: at }) : t("schedules.cadence.month", { day: monthDay, time: at });
      case "year":
        return t("schedules.cadence.year", { date: `${monthName(row.month ?? 1)} ${monthDay}`, time: at });
      default:
        return t("schedules.cadence.day", { time: at });
    }
  };
  return (row: Cadence) => {
    const said = row.timezone && !sameClock(row.timezone, HERE) ? t("schedules.cadence.away", { when: when(row), zone: row.timezone.replaceAll("_", " ") }) : when(row);
    return row.until && row.every !== "once" ? t("schedules.cadence.until", { when: said, date: day(row.until) }) : said;
  };
}

/** What starts a routine, in a few words: "Every day at 10:00 AM", "Mail from acme.com". */
export function useStarts() {
  const schedules = useSchedules().data?.schedules ?? [];
  const cadence = useCadence();
  return (routine: RoutineRow) => {
    const row = routine.kind === "time" ? schedules.find((item) => String(item.id) === routine.ref) : undefined;
    return row ? cadence(row) : routine.waits_text || routine.trigger;
  };
}

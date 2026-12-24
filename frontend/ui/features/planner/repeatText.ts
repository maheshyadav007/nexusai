import type { Reminder } from "@/ui/client/contracts.generated";
import { t, type StringKey } from "../../strings";

const HOUR_MINUTES = 60;
const WEEKDAYS = [0, 1, 2, 3, 4];
const WEEKENDS = [5, 6];
const same = (a: readonly number[], b: readonly number[]) => a.length === b.length && a.every((day, i) => day === b[i]);
type Rule = Pick<Reminder, "repeat" | "every_minutes" | "days" | "window_start" | "window_end" | "until">;

const daysText = (days: readonly number[]) => (same(days, WEEKDAYS) ? t("reminders.repeat.days.weekdays") : same(days, WEEKENDS) ? t("reminders.repeat.days.weekends") : days.map((d) => t(`reminders.day.${d}` as StringKey)).join(t("rules.said.and")));

function every(minutes: number): string {
  if (minutes === HOUR_MINUTES) return t("reminders.repeat.interval.hour");
  return minutes % HOUR_MINUTES === 0 ? t("reminders.repeat.interval.hours", { count: minutes / HOUR_MINUTES }) : t("reminders.repeat.interval.minutes", { count: minutes });
}

/** How a reminder repeats, in words: "Every hour, 10:00–20:00, Mon–Fri, until 31 Dec". */
export function repeatText(rule: Rule, day: (value: string) => string): string {
  const days = rule.days ?? [];
  // "Every day, Mon–Fri" says two things; the days are enough.
  const parts = rule.repeat === "day" && days.length ? [] : [rule.repeat === "interval" ? every(rule.every_minutes ?? HOUR_MINUTES) : t(`reminders.repeat.${rule.repeat}` as StringKey)];
  if (rule.window_start && rule.window_end) parts.push(t("reminders.repeat.window", { start: rule.window_start, end: rule.window_end }));
  if (days.length) parts.push(daysText(days));
  if (rule.until) parts.push(t("reminders.repeat.until", { date: day(rule.until) }));
  return parts.join(t("reminders.repeat.join"));
}

"use client";

import { addDays, type Todo } from "@/ui/client/todos";
import { useDateOnly, useTimeOnly } from "@/ui/client/format";
import { t } from "@/ui/strings";

/** A day in a word or two: "Fri" within a week either way, else "6 Jan". `full` says today and
 *  tomorrow, and the date beside the weekday. */
export function useDayWord(today: string): (day: string, full?: boolean) => string {
  const date = useDateOnly();
  const weekday = new Intl.DateTimeFormat(undefined, { weekday: "short" });
  return (day, full = false) => {
    if (full && day === today) return t("todo.day.today");
    if (full && day === addDays(today, 1)) return t("todo.day.tomorrow");
    const word = weekday.format(new Date(`${day}T12:00`));
    if (full) return `${word} ${date(day)}`;
    return day > addDays(today, -7) && day < addDays(today, 7) ? word : date(day);
  };
}

/** When a to-do is, for the end of its row. Under Today the heading already says the day. */
export function useWhenWord(today: string): (todo: Todo, sayToday: boolean) => string {
  const dayWord = useDayWord(today);
  const clock = useTimeOnly();
  return (todo, sayToday) => {
    if (!todo.day) return "";
    const time = todo.time ? clock(`${todo.day}T${todo.time}`) : "";
    if (todo.day === today) return time || (sayToday ? t("todo.day.today") : "");
    return [dayWord(todo.day), time].filter(Boolean).join(" ");
  };
}

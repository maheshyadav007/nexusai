/** Times as people type them: "11:20", "1120", "3pm", "3.30 p". */
const TYPED = /^(\d{1,2})(?:[:.h ]?(\d{2}))?([ap])?m?$/;
const HALF_DAY = 12;
// Said without AM or PM, an hour from here up to noon is the morning's; the rest are after noon.
const MORNING = 7;
const LAST_MINUTE = 59;
const STEP = 30;
const MINUTES = 5;

const clock = (hour: number, minute: number) => `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;

/** What typed words can mean, as "HH:MM", the likelier first. None when they're no time. Without AM
 *  or PM, where times are written with them (`twelve`), both halves of the day are offered. */
export function timesFor(text: string, twelve: boolean): string[] {
  const words = text.toLowerCase().replace(/\s+/g, " ").replace(/\.?m\.?$/, "").replace(/ ?([ap])$/, "$1").trim();
  const [, hours, minutes = "0", half] = TYPED.exec(words) ?? [];
  if (!hours) return [];
  const [hour, minute] = [Number(hours), Number(minutes)];
  if (minute > LAST_MINUTE || hour >= 2 * HALF_DAY) return [];
  const [early, late] = [clock(hour % HALF_DAY, minute), clock((hour % HALF_DAY) + HALF_DAY, minute)];
  if (half) return hour < 1 || hour > HALF_DAY ? [] : [half === "p" ? late : early];
  if (!twelve || hour < 1 || hour > HALF_DAY || hours.startsWith("0")) return [clock(hour, minute)];
  return hour >= MORNING && hour < HALF_DAY ? [early, late] : [late, early];
}

const hourOf = (time: string) => Number(time.slice(0, 2));
const minuteOf = (time: string) => Number(time.slice(3));

/** The hours to pick from, each with the time it gives: from 12 in the same half of the day, or, with
 *  no time yet (`fresh`), in the half people mean by it. */
export function hoursOf(time: string, twelve: boolean, fresh: boolean): string[] {
  if (!twelve) return Array.from({ length: 2 * HALF_DAY }, (_, hour) => clock(hour, minuteOf(time)));
  const late = hourOf(time) >= HALF_DAY;
  return Array.from({ length: HALF_DAY }, (_, hour) => clock(hour + ((fresh ? hour < MORNING : late) ? HALF_DAY : 0), minuteOf(time)));
}

/** Every five minutes of its hour, with its own when that's another. */
export function minutesOf(time: string): string[] {
  const all = Array.from({ length: 60 / MINUTES }, (_, n) => clock(hourOf(time), n * MINUTES));
  return all.includes(time) ? all : [...all, time].sort();
}

export const withHalf = (time: string, half: "am" | "pm") => clock((hourOf(time) % HALF_DAY) + (half === "pm" ? HALF_DAY : 0), minuteOf(time));

/** The next half hour after it, or the one before, around the clock. */
export function stepped(time: string, by: 1 | -1): string {
  const day = 2 * HALF_DAY * 60;
  const at = hourOf(time) * 60 + minuteOf(time);
  const next = ((by > 0 ? Math.floor(at / STEP) + 1 : Math.ceil(at / STEP) - 1) * STEP + day) % day;
  return clock(Math.floor(next / 60), next % 60);
}

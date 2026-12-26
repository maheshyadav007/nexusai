/** Times as people type them: "11:20", "1120", "3pm", "3.30 p". */
const TYPED = /^(\d{1,2})(?:[:.h ]?(\d{2}))?([ap])?m?$/;
const HALF_DAY = 12;
// Said without AM or PM, an hour from here up to noon is the morning's; the rest are after noon.
const MORNING = 7;
const LAST_MINUTE = 59;
const STEP = 30;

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

/** Every half hour of the day, with the one it has when that's another. */
export function halfHours(own: string): string[] {
  const all = Array.from({ length: (2 * HALF_DAY * 60) / STEP }, (_, n) => clock(Math.floor((n * STEP) / 60), (n * STEP) % 60));
  return !own || all.includes(own) ? all : [...all, own].sort();
}

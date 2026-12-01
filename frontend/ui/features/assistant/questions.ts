import { t } from "../../strings";

export interface AskedQuestion {
  question: string;
  header?: string;
  options: readonly string[];
  details?: readonly string[];
  multiple: boolean;
}

/** What one question's answer reads as: the options picked and anything typed, or nothing. */
export const answerOf = (picked: readonly string[], other: string) => [...picked, ...(other.trim() ? [other.trim()] : [])].join(", ");

/** One question's answer changed. The list grows to reach it: the questions stream in one at a
 *  time, so the card first held a slot for the first only, and typing on the second did nothing
 *  (2026-12-01). */
export function withAnswer<T>(list: readonly T[], index: number, value: T, empty: T): T[] {
  const next = [...list];
  while (next.length <= index) next.push(empty);
  next[index] = value;
  return next;
}

/** Several answers in one reply the agent reads: each question, then its answer or "skipped". */
export function joinAnswers(questions: readonly AskedQuestion[], answers: readonly string[]) {
  return questions.map((item, index) => `${item.question} ${answers[index] || t("chat.question.skipped")}`).join("\n");
}

/** How many of the joined answers were given; skipped ones are listed when opened but not counted. */
export function answeredCount(lines: readonly string[]) {
  return lines.filter((line) => !line.endsWith(` ${t("chat.question.skipped")}`)).length;
}

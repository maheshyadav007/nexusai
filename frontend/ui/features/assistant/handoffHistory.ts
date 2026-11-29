import type { TaskStep, TeamMessage, TeamTask } from "@/ui/client/contracts.generated";

/** What happened to one hand-over, in order (2026-11-29): handed over, each round of work, each
 *  report or question and what the giver did with it, and how it ended. The chat shows it inside
 *  the task's one row; the marks on the row are each time the agent came back. */
export type HistoryEntry =
  | { kind: "handed"; time: string; text: string }
  | { kind: "work"; from: string; to: string | null; steps: readonly TaskStep[]; again: boolean }
  | { kind: "report"; time: string; text: string; mark: Mark }
  | { kind: "asked"; time: string; text: string }
  | { kind: "answered"; time: string; text: string }
  | { kind: "sentBack"; time: string; text: string }
  | { kind: "more"; time: string; text: string }
  | { kind: "checked"; time: string; text: string }
  | { kind: "notAccepted"; time: string; text: string }
  | { kind: "canceled"; time: string; text: string }
  | { kind: "stopped"; text: string };

/** How a report or question ended: accepted, sent back, asked for more, not accepted, still
 *  being checked; a question; a stop. */
export type Mark = "accepted" | "sentBack" | "more" | "notAccepted" | "checking" | "question" | "stopped";

const OPEN = new Set(["queued", "working", "input_required"]);

export function history(task: TeamTask, messages: readonly TeamMessage[], steps: readonly TaskStep[]): { entries: HistoryEntry[]; marks: Mark[] } {
  const ordered = [...messages].sort((a, b) => a.time.localeCompare(b.time) || a.id - b.id);
  const entries: HistoryEntry[] = [];
  const marks: Mark[] = [];
  const byOwner = (message: TeamMessage) => message.sender === task.owner;
  let workFrom: string | null = task.created;
  let rounds = 0;
  // The work since the last thing the giver said, up to `until` (or still going).
  const work = (until: string | null) => {
    if (workFrom === null) return;
    const done = steps.filter((step) => step.started >= (workFrom as string) && (until === null || step.started <= until));
    if (done.length || until === null) entries.push({ kind: "work", from: workFrom, to: until, steps: done, again: rounds > 0 });
    rounds += 1;
    workFrom = null;
  };
  // What the giver did after the report before it, which is what that report's mark shows.
  const settle = (mark: Mark) => {
    for (let index = entries.length - 1; index >= 0; index -= 1) {
      const entry = entries[index]!;
      if (entry.kind === "report" && entry.mark === "checking") {
        entry.mark = mark;
        marks[marks.lastIndexOf("checking")] = mark;
        return;
      }
    }
  };
  const lastReject = ordered.filter((message) => message.kind === "reject").at(-1);
  for (const message of ordered) {
    if (message.kind === "assign") {
      entries.push({ kind: "handed", time: message.time, text: message.text });
      workFrom = message.time;
    } else if (message.kind === "report" && byOwner(message)) {
      work(message.time);
      entries.push({ kind: "report", time: message.time, text: message.text, mark: "checking" });
      marks.push("checking");
    } else if (message.kind === "ask" && byOwner(message)) {
      work(message.time);
      entries.push({ kind: "asked", time: message.time, text: message.text });
      marks.push("question");
    } else if (message.kind === "answer") {
      entries.push({ kind: "answered", time: message.time, text: message.text });
      workFrom = message.time;
    } else if (message.kind === "verify") {
      settle("accepted");
      entries.push({ kind: "checked", time: message.time, text: message.text });
    } else if (message.kind === "reject") {
      // The first reject sends it back to be redone; a second one, which ends it, isn't accepted.
      const final = message === lastReject && task.state === "rejected";
      settle(final ? "notAccepted" : "sentBack");
      entries.push({ kind: final ? "notAccepted" : "sentBack", time: message.time, text: message.text });
      if (!final) workFrom = message.time;
    } else if (message.kind === "note" && !byOwner(message)) {
      // The giver asking for more on the same task.
      settle("more");
      entries.push({ kind: "more", time: message.time, text: message.text });
      workFrom = message.time;
    } else if (message.kind === "cancel") {
      entries.push({ kind: "canceled", time: message.time, text: message.text });
      workFrom = null;
    }
  }
  if (OPEN.has(task.state) && task.state !== "input_required") work(null);
  if (task.state === "failed" || task.state === "blocked") {
    entries.push({ kind: "stopped", text: task.failure ?? "" });
    marks.push("stopped");
  }
  return { entries, marks };
}

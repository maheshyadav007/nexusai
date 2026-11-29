import { describe, expect, it } from "vitest";
import type { TaskStep, TeamMessage, TeamTask } from "../ui/client/contracts.generated";
import { history } from "../ui/features/assistant/handoffHistory";

// A hand-over from Posty ("session") to the Brief writer ("daily-prep"), at minute marks.
const at = (minute: number, second = 0) => `2026-11-29T14:${String(minute).padStart(2, "0")}:${String(second).padStart(2, "0")}+00:00`;
const task = (state: TeamTask["state"], failure: string | null = null): TeamTask => ({
  id: 6, objective: "Update the Today brief", expected_output: "", done_criteria: "", references: [], assigner: "session", owner: "daily-prep",
  state, outcome: null, evidence: [], verdict: null, failure, untrusted: false, parent: null, due: null, budget_tokens: 3000, tokens_used: 0, attempts: 0,
  owner_session: "run", assigner_session: "chat", created: at(12), updated: at(20),
});
let id = 0;
const said = (kind: string, minute: number, sender: string, text = kind): TeamMessage => ({ id: (id += 1), task_id: 6, kind, sender, recipient: null, text, time: at(minute), untrusted: false });
const step = (minute: number, tool = "read_item"): TaskStep => ({ tool, input: {}, status: "done", started: at(minute, 30) });
const kinds = (entries: { kind: string }[]) => entries.map((entry) => entry.kind);

describe("a hand-over's history, in order", () => {
  it("done first time: handed over, worked, reported, checked", () => {
    const { entries, marks } = history(task("verified"), [said("assign", 12, "session"), said("report", 13, "daily-prep"), said("verify", 14, "session")], [step(12), step(12, "update_brief")]);
    expect(kinds(entries)).toEqual(["handed", "work", "report", "checked"]);
    expect(marks).toEqual(["accepted"]);
    expect(entries[1]).toMatchObject({ kind: "work", again: false });
    expect((entries[1] as unknown as { steps: TaskStep[] }).steps).toHaveLength(2);
  });

  it("sent back, then done: each round of work and what the giver did, in its place", () => {
    const messages = [said("assign", 12, "session"), said("report", 13, "daily-prep"), said("reject", 14, "session", "keep the Aadhaar matter"), said("report", 16, "daily-prep"), said("verify", 17, "session")];
    const { entries, marks } = history(task("verified"), messages, [step(12), step(15, "update_brief")]);
    expect(kinds(entries)).toEqual(["handed", "work", "report", "sentBack", "work", "report", "checked"]);
    expect(marks).toEqual(["sentBack", "accepted"]);
    expect(entries[3]).toMatchObject({ text: "keep the Aadhaar matter" });
    expect(entries[4]).toMatchObject({ kind: "work", again: true });
  });

  it("the second reject ends it: not accepted, not sent back", () => {
    const messages = [said("assign", 12, "session"), said("report", 13, "daily-prep"), said("reject", 14, "session"), said("report", 16, "daily-prep"), said("reject", 17, "session", "still not saved")];
    const { entries, marks } = history(task("rejected"), messages, []);
    expect(marks).toEqual(["sentBack", "notAccepted"]);
    expect(entries.at(-1)).toMatchObject({ kind: "notAccepted", text: "still not saved" });
  });

  it("asked for more on the same task", () => {
    const messages = [said("assign", 12, "session"), said("report", 13, "daily-prep"), said("note", 14, "session", "also the RTGS alert"), said("report", 15, "daily-prep"), said("verify", 16, "session")];
    const { entries, marks } = history(task("verified"), messages, [step(12), step(14)]);
    expect(kinds(entries)).toEqual(["handed", "work", "report", "more", "work", "report", "checked"]);
    expect(marks).toEqual(["more", "accepted"]);
  });

  it("a question, then its answer, then the work goes on", () => {
    const messages = [said("assign", 12, "session"), said("ask", 13, "daily-prep", "Weekdays or every day?"), said("answer", 14, "session", "Weekdays")];
    const { entries, marks } = history(task("working"), messages, [step(12), step(14)]);
    expect(kinds(entries)).toEqual(["handed", "work", "asked", "answered", "work"]);
    expect(marks).toEqual(["question"]);
    expect(entries.at(-1)).toMatchObject({ kind: "work", to: null });
  });

  it("waiting on its question: no work shown as going on", () => {
    const { entries } = history(task("input_required"), [said("assign", 12, "session"), said("ask", 13, "daily-prep")], [step(12)]);
    expect(kinds(entries)).toEqual(["handed", "work", "asked"]);
  });

  it("couldn't finish: the stop, with why, ends it", () => {
    const { entries, marks } = history(task("failed", "Gmail's sign-in has expired"), [said("assign", 12, "session")], [step(12)]);
    expect(kinds(entries)).toEqual(["handed", "stopped"]);
    expect(marks).toEqual(["stopped"]);
    expect(entries.at(-1)).toMatchObject({ text: "Gmail's sign-in has expired" });
  });

  it("still working, before any report: the work so far, still going", () => {
    const { entries, marks } = history(task("working"), [said("assign", 12, "session")], [step(12), step(13)]);
    expect(kinds(entries)).toEqual(["handed", "work"]);
    expect(entries[1]).toMatchObject({ to: null });
    expect(marks).toEqual([]);
  });

  it("reported and not yet checked", () => {
    const { marks } = history(task("reported"), [said("assign", 12, "session"), said("report", 13, "daily-prep")], []);
    expect(marks).toEqual(["checking"]);
  });

  it("canceled", () => {
    const { entries } = history(task("canceled"), [said("assign", 12, "session"), said("cancel", 13, "session", "Not needed")], []);
    expect(kinds(entries)).toEqual(["handed", "canceled"]);
  });
});

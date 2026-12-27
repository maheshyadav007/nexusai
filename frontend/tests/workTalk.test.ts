import { describe, expect, it } from "vitest";
import type { TeamMessage } from "@/ui/client/contracts.generated";
import { placeTalk, sentText, type TalkTurn } from "../ui/features/assistant/workTalk";

const at = (second: number) => new Date(Date.UTC(2026, 11, 26, 10, 0, second)).toISOString();
const said = (id: number, kind: string, sender: string, text: string, second: number): TeamMessage => ({ id, task_id: 1, kind, sender, recipient: null, text, time: at(second), untrusted: false });
const turn = (role: string, origin: string, text: string, second: number): TalkTurn => ({ role, origin, text, time: at(second) });

describe("what was said on a task, in its agent's chat", () => {
  it("stands before the run it started, or at the end while nothing answers it yet", () => {
    const { at: placed, end } = placeTalk(
      [said(1, "assign", "session", "Compare", 0), said(2, "ask", "lead", "Which quote?", 5), said(3, "answer", "session", "The new one", 8), said(4, "reject", "session", "Prices are missing", 20)],
      [turn("user", "task", "Task 1 from Posty: Compare", 1), turn("assistant", "", "Reading.", 2), turn("user", "task", "Task 1 from Posty: Compare", 9), turn("assistant", "", "Done.", 10)],
      "lead",
    );
    expect(placed.get(0)?.map((one) => one.text)).toEqual(["Compare"]);
    expect(placed.get(2)?.map((one) => one.text)).toEqual(["Which quote?", "The new one"]);
    expect(end.map((one) => one.text)).toEqual(["Prices are missing"]);
  });

  it("never says twice what the chat shows already", () => {
    const { at: placed, end, sent } = placeTalk(
      [said(1, "note", "person", "Add shipping", 3), said(2, "report", "lead", "Shipping is\n12,000.", 6), said(3, "verify", "session", "Checked", 7)],
      [turn("user", "person", "Add shipping", 3), turn("assistant", "", "Shipping is 12,000.", 5)],
      "lead",
    );
    expect(placed.size).toBe(0);
    expect(end).toEqual([]);
    // It's the answer itself that was sent.
    expect([...sent.keys()]).toEqual([1]);
  });

  it("knows which answer was sent when the same words were said twice", () => {
    const { sent } = placeTalk([said(1, "report", "mail", "Done.", 3), said(2, "report", "mail", "Done.", 9)], [turn("user", "task", "Task", 1), turn("assistant", "", "Done.", 2), turn("user", "task", "Again", 7), turn("assistant", "", "Looking. Done.", 8)], "mail");
    expect([...sent.keys()]).toEqual([1, 3]);
    expect(sentText(["Looking.", "Done."], "Done.")).toBe(1);
    expect(sentText(["Looking.", "Half of it"], "Looking. Half of it")).toBe(1);
  });

  it("shows a result the agent only reported", () => {
    const { end } = placeTalk([said(2, "report", "mail", "Moved 3 threads", 6)], [turn("user", "task", "Task", 1), turn("assistant", "", "Reported.", 5)], "mail");
    expect(end.map((one) => one.text)).toEqual(["Moved 3 threads"]);
  });
});

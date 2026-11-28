import { describe, expect, it } from "vitest";
import { answeredCount, answerOf, joinAnswers } from "../ui/features/assistant/questions";

const asked = [
  { question: "Standards mail?", options: ["I act on it"], multiple: false },
  { question: "Who matters?", options: ["Meera Iyer", "HR"], multiple: true },
  { question: "Newsletters?", options: ["Worth knowing"], multiple: false },
];

describe("questions asked together", () => {
  it("joins picks and a typed answer", () => {
    expect(answerOf(["Meera Iyer", "HR"], "  my team ")).toBe("Meera Iyer, HR, my team");
    expect(answerOf([], " ")).toBe("");
  });

  it("says skipped for an unanswered question", () => {
    expect(joinAnswers(asked, ["I act on it", "Meera Iyer", ""]).split("\n")).toEqual(["Standards mail? I act on it", "Who matters? Meera Iyer", "Newsletters? Skipped"]);
  });

  it("doesn't count a skipped question as an answer", () => {
    expect(answeredCount(joinAnswers(asked, ["I act on it", "Meera Iyer", ""]).split("\n"))).toBe(2);
  });
});

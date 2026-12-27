import { expect, it } from "vitest";
import { planSaved } from "../ui/features/assistant/ThinkingTrace";

it("says how far the task is as it was saved, not as it was asked for", () => {
  expect(planSaved("Saved: 0 of 3 steps done. \"Ask Ravi\" isn't done: Ravi hasn't answered.")).toBe("0 of 3 steps done");
  expect(planSaved("Plan saved: 2 of 4 steps done.")).toBe("2 of 4 steps done");
  expect(planSaved("Not done: give the steps.")).toBeUndefined();
  expect(planSaved(undefined)).toBeUndefined();
});

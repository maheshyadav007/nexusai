import { readFileSync } from "node:fs";
import { expect, it } from "vitest";

/** Ids mean nothing to a person: what a call names by id comes from the backend, by title. */
it("no tool's chip in the trace is an argument that holds an id", () => {
  const source = readFileSync("ui/features/assistant/ThinkingTrace.tsx", "utf8");
  const chips = [...source.matchAll(/chip: "(\w+)"/g)].map((found) => found[1] ?? "");
  expect(chips.length).toBeGreaterThan(0);
  expect(chips.filter((chip) => /_ids?$|^(id|keys?|changes)$/.test(chip))).toEqual([]);
});

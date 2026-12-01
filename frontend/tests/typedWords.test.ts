import { describe, expect, it } from "vitest";
import { ERASE_MS, GAP_MS, HOLD_MS, TYPE_MS, shuffled, steps } from "../ui/shell/typedWords";
import { t } from "../ui/strings";

describe("Posty's words in the island", () => {
  it("comes once each before any comes again", () => {
    const words = t("island.words").split(", ");
    const bag = shuffled(words);
    expect(new Set(bag).size).toBe(words.length);
    expect([...bag].sort()).toEqual([...words].sort());
  });

  it("types a word up, holds it, erases it, then pauses", () => {
    const shown = steps("doodle");
    expect(shown.slice(0, 6).map((step) => step.text)).toEqual(["d", "do", "doo", "dood", "doodl", "doodle"]);
    expect(shown.slice(0, 6).every((step) => step.typing && step.ms === TYPE_MS)).toBe(true);
    expect(shown[6]).toEqual({ text: "doodle", ms: HOLD_MS, typing: false });
    expect(shown.slice(7, 13).map((step) => step.text)).toEqual(["doodl", "dood", "doo", "do", "d", ""]);
    expect(shown.slice(7, 13).every((step) => step.ms === ERASE_MS)).toBe(true);
    expect(shown.at(-1)).toEqual({ text: "", ms: GAP_MS, typing: false });
  });

  it("every word fits the island with its sentence", () => {
    // 360 px holds about 40 characters of the italic serif at the island's size.
    for (const word of t("island.words").split(", ")) {
      expect(t("island.chill", { name: "Posty", word }).length).toBeLessThanOrEqual(40);
    }
  });
});

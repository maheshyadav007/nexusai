import { expect, it } from "vitest";
import { INK_NIB } from "../ui/icons/sets/inkNib";
import { NAV_INTEGRATIONS, NAV_SECTIONS, NAV_TOP } from "../ui/shell/nav";

it("draws every left bar row in the bar's own set, so none falls back to another style", () => {
  const icons = [...NAV_TOP, ...NAV_SECTIONS.flatMap((section) => section.items), NAV_INTEGRATIONS].map((item) => item.icon);
  expect([...icons, "readByAi" as const, "keptFromAi" as const].filter((icon) => !INK_NIB[icon])).toEqual([]);
});

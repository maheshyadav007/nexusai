import { describe, expect, it } from "vitest";
import type { DocumentRow } from "@/ui/client/contracts.generated";
import { nameAndType, sectionsOf, wordsIn } from "@/ui/features/documents/fileList";

const file = (key: string, date: Date) => ({ key, name: `${key}.pdf`, date: date.toISOString() }) as DocumentRow;

describe("the Documents list", () => {
  it("splits a name from its type, and leaves a name that has none", () => {
    expect(nameAndType("Offsite plan.docx")).toEqual({ name: "Offsite plan", type: "DOCX" });
    expect(nameAndType("Release 4.2 schedule.xlsx")).toEqual({ name: "Release 4.2 schedule", type: "XLSX" });
    expect(nameAndType("README")).toEqual({ name: "README", type: "" });
    expect(nameAndType(".env")).toEqual({ name: ".env", type: "" });
    expect(nameAndType("Dr. Rao")).toEqual({ name: "Dr. Rao", type: "" });
  });

  it("puts files under today, this week from Monday, then months", () => {
    const thursday = new Date(2026, 11, 24, 15);
    const sections = sectionsOf([
      file("now", new Date(2026, 11, 24, 0, 5)),
      file("monday", new Date(2026, 11, 21, 0, 5)),
      file("sunday", new Date(2026, 11, 20, 23, 55)),
      file("november", new Date(2026, 10, 3)),
      file("lastYear", new Date(2025, 11, 30)),
    ], thursday.getTime());
    expect(sections.map((section) => [section.id, section.rows.map((row) => row.key)])).toEqual([
      ["today", ["now"]], ["week", ["monday"]], ["2026-12", ["sunday"]], ["2026-11", ["november"]], ["2025-12", ["lastYear"]],
    ]);
    // On a Monday there's no rest of the week, and a week that began last month keeps its days.
    expect(sectionsOf([file("sunday", new Date(2026, 11, 20, 9))], new Date(2026, 11, 21, 9).getTime()).map((one) => one.id)).toEqual(["2026-12"]);
    expect(sectionsOf([file("monday", new Date(2026, 11, 28, 9))], new Date(2027, 0, 1, 9).getTime()).map((one) => one.id)).toEqual(["week"]);
  });

  it("marks the words together, or each of them, once", () => {
    const marked = (text: string, query: string) => wordsIn(text, query).map(([from, to]) => text.slice(from, to));
    expect(marked("Late delivery is credited", "late delivery")).toEqual(["Late delivery"]);
    expect(marked("Delivery may be late", "late delivery")).toEqual(["Delivery", "late"]);
    expect(marked("banana", "an na")).toEqual(["anana"]);
    expect(marked("Anything", "  ")).toEqual([]);
    expect(marked("a+b (c)", "(c")).toEqual(["(c"]);
  });
});

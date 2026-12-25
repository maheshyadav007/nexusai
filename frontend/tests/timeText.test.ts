import { describe, expect, it } from "vitest";
import { halfHours, timesFor } from "@/ui/primitives/timeText";

describe("times as people type them", () => {
  it.each([["11:20", ["11:20", "23:20"]], ["3", ["15:00", "03:00"]], ["3pm", ["15:00"]], ["3:30 P.M.", ["15:30"]], ["3.30 p", ["15:30"]], ["1120", ["11:20", "23:20"]], ["130", ["13:30", "01:30"]], ["12", ["12:00", "00:00"]], ["12 am", ["00:00"]], ["17:00", ["17:00"]], ["07:15", ["07:15"]], ["11:00\u202fAM", ["11:00"]]])("reads %s", (typed, times) => {
    expect(timesFor(typed, true)).toEqual(times);
  });

  it("offers one time where the day is written in 24 hours, and none for what isn't a time", () => {
    expect(timesFor("3", false)).toEqual(["03:00"]);
    for (const text of ["", "noon", "25:00", "11:70", "13pm", "11:"]) expect(timesFor(text, true)).toEqual([]);
  });

  it("lists every half hour, with the one it has in its place", () => {
    expect(halfHours("")).toHaveLength(48);
    expect(halfHours("11:20").slice(21, 25)).toEqual(["10:30", "11:00", "11:20", "11:30"]);
  });
});

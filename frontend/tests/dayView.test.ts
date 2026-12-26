import { describe, expect, it } from "vitest";
import type { DayMark, RoutineCheck, RoutineRow, RoutineRunRow, WakeUp } from "../ui/client/contracts.generated";
import { columnsOf, dayView, nextOf, partOfDay } from "../ui/features/agent/routines/dayView";
import { sameClock } from "../ui/features/agent/routines/useCadence";

const NOW = new Date(2026, 11, 24, 13, 0).getTime();
/** A moment by the wall clock here, days from today. */
const at = (hour: number, minute = 0, days = 0) => new Date(2026, 11, 24 + days, hour, minute).toISOString();
const run = (more: Partial<RoutineRunRow>): RoutineRunRow => ({ id: 1, time: at(8), status: "done", seen: false, ...more }) as RoutineRunRow;
let ids = 0;
const routine = (name: string, more: Partial<RoutineRow> = {}): RoutineRow => ({ id: ++ids, kind: "time", ref: String(ids), name, trigger: "", enabled: true, status: "kept", skills: [], arguments: {}, outcome: "", context: "", deliver_to: "chat", success_check: "", avoid: "", helpers: [], version: 1, ...more });
const wakeup = (purpose: string, more: Partial<WakeUp> = {}): WakeUp => ({ id: ++ids, session: "chat", title: purpose, purpose, due: at(16), set_by: "person", set_at: "", set_in_turn: null, status: "waiting", late: false, error: null, turn: null, ...more });
const view = (parts: Partial<Parameters<typeof dayView>[0]>) => dayView({ routines: [], wakeups: [], schedules: [], checks: [], marks: [], now: NOW, ...parts });
const names = (items: readonly { name: string }[]) => items.map((item) => item.name);

describe("the Routines page's day", () => {
  it("puts each thing where it belongs, soonest first, whatever it is", () => {
    const day = view({
      routines: [routine("Evening", { next_run: at(21) }), routine("Tomorrow", { next_run: at(9, 0, 1) }), routine("New mail", { kind: "mail", waits_text: "Mail from acme.com" }), routine("Off", { enabled: false }), routine("Ran once", { enabled: false, over: true })],
      wakeups: [wakeup("Ask Sara"), wakeup("Next week", { due: at(9, 0, 7) }), wakeup("Ravi's answer", { due: null, waits_for: { on: "message", room: 1 }, waits_text: "An answer in plm-core" })],
      schedules: [{ id: 90, title: "Daily prep", kind: "daily-prep", next_run: at(6, 0, 1), last_run: null, last_session: null }],
    });
    expect(names(day.today)).toEqual(["Ask Sara", "Evening"]);
    expect(names(day.later)).toEqual(["Daily prep", "Tomorrow", "Next week"]);
    expect(day.waiting.map((item) => [item.name, item.waits])).toEqual([["New mail", "Mail from acme.com"], ["Ravi's answer", "An answer in plm-core"]]);
    expect([day.needs, day.paused]).toEqual([[], 1]);
    expect(nextOf(day)?.name).toBe("Ask Sara");
  });

  it("asks for the person until they've looked, and still says when it runs next", () => {
    const failed = routine("Portal", { next_run: at(8, 0, 1), last_run: run({ result: "failed", summary: "The sign-in expired" }) });
    const day = view({ routines: [failed], wakeups: [wakeup("Build", { status: "missed", due: at(11) })] });
    expect(day.needs.map((item) => [item.name, item.state, item.reason])).toEqual([["Build", "missed", ""], ["Portal", "failed", "The sign-in expired"]]);
    expect(names(day.later)).toEqual(["Portal"]);
    expect(view({ routines: [{ ...failed, last_run: run({ result: "failed", seen: true }) }] }).needs).toEqual([]);
  });

  it("shows a check that's down, and not one that's switched off", () => {
    const status = routine("Status page", { kind: "check" });
    const checks = [{ id: Number(status.ref), title: "", url: "", every_minutes: 5, state: "failing", last_result: "503" } as RoutineCheck];
    expect(view({ routines: [status], checks }).needs.map((item) => item.reason)).toEqual(["503"]);
    expect(view({ routines: [{ ...status, enabled: false }], checks }).needs).toEqual([]);
  });

  it("leads with what's running, and nothing running is called next", () => {
    const news = routine("News", { next_run: at(15) });
    const day = view({ routines: [news], wakeups: [wakeup("Held", { status: "queued", due: at(12) })], marks: [{ time: at(12, 55), state: "running", name: "News", routine: news.id, run: 4 }] });
    expect(day.today.map((item) => item.state)).toEqual(["queued", "running", "upcoming"]);
    expect(nextOf(day)?.at).toBe(at(15));
  });

  it("an empty day has nothing in it, and a quiet one's next is tomorrow's", () => {
    expect(nextOf(view({}))).toBeUndefined();
    const quiet = view({ wakeups: [wakeup("Look again", { due: at(9, 30, 1) })] });
    expect([quiet.today.length, nextOf(quiet)?.name]).toEqual([0, "Look again"]);
  });
});

describe("the day's ruler", () => {
  const mark = (hour: number, minute: number, state: DayMark["state"] = "upcoming"): DayMark => ({ time: at(hour, minute), state, name: "" });
  it("places by the wall clock", () => {
    expect([partOfDay(at(0)), partOfDay(at(12)), partOfDay(at(18))]).toEqual([0, 0.5, 0.75]);
  });
  it("stacks what would touch, and never what's done with what's to come", () => {
    const spots = columnsOf([mark(16, 20), mark(16, 0), mark(16, 30), mark(12, 55, "done"), mark(13, 5)]);
    expect(spots.map((spot) => spot.marks.length)).toEqual([1, 1, 2, 1]);
  });
  it("keeps every mark of a day that runs something each minute", () => {
    const busy = Array.from({ length: 1440 }, (_, minute) => mark(0, minute));
    const spots = columnsOf(busy);
    expect(spots).toHaveLength(48);
    expect(spots.flatMap((spot) => spot.marks)).toHaveLength(1440);
  });
});

describe("whose clock a routine runs by", () => {
  it("one place under two names is the same clock, and another place's isn't", () => {
    expect(sameClock("Asia/Kolkata", "Asia/Calcutta")).toBe(true);
    expect(sameClock("Europe/London", "UTC")).toBe(false);
    expect(sameClock("Asia/Kolkata", "Asia/Seoul")).toBe(false);
  });
});

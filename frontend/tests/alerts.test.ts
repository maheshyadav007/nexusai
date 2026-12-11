import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { alertFor, NEWS_KINDS, type AlertState } from "@/ui/client/alerts";

const away: AlertState = { muted: false, off: [], hushed: false, inFront: false, finished: "A chat finished" };
const notice = (kind: string, title = "T") => ({ type: "notification.added", payload: { kind, title, detail: "D", link: "/x" } });

describe("alertFor", () => {
  it("pops up what needs the person (NT-1): urgent mail, a mention, a due item, a finished chat", () => {
    expect(alertFor(notice("urgent-mail"), away)).toEqual({ sound: true, pop: { title: "T", body: "D", link: "/x" } });
    expect(alertFor(notice("messages"), away)?.pop?.link).toBe("/x");
    expect(alertFor(notice("reminder"), away)?.pop).not.toBeNull();
    expect(alertFor({ type: "session.changed", payload: { id: "s1", status: "done" } }, away)?.pop).toEqual({ title: "A chat finished", body: "", link: "/agent/sessions/s1" });
  });

  it("keeps news out: no sound, no pop-up", () => {
    for (const kind of NEWS_KINDS) expect(alertFor(notice(kind), away)).toBeNull();
    expect(alertFor({ type: "session.changed", payload: { id: "mail-agent", status: "done" } }, away)).toBeNull();
  });

  it("in front, only the sound: the app shows it itself", () => {
    expect(alertFor(notice("reminder"), { ...away, inFront: true })).toEqual({ sound: true, pop: null });
  });

  it("quiet hours hold back all but urgent mail (NT-5)", () => {
    const hushed = { ...away, hushed: true };
    expect(alertFor(notice("reminder"), hushed)).toBeNull();
    expect(alertFor(notice("messages"), hushed)).toBeNull();
    expect(alertFor(notice("urgent-mail"), hushed)?.pop).not.toBeNull();
  });

  it("a kind switched off is neither heard nor shown (ST-5); muting sound keeps the pop-up", () => {
    expect(alertFor(notice("reminder"), { ...away, off: ["reminder"] })).toBeNull();
    expect(alertFor(notice("reminder"), { ...away, muted: true })).toEqual({ sound: false, pop: { title: "T", body: "D", link: "/x" } });
  });

  it("news kinds match the backend's", () => {
    const python = readFileSync(join(__dirname, "../../backend/src/nexusai/modules/notifications/module.py"), "utf8");
    const listed = /NEWS_KINDS = frozenset\(\{([^}]*)\}\)/.exec(python)?.[1] ?? "";
    expect([...listed.matchAll(/"([a-z-]+)"/g)].map((match) => match[1]).sort()).toEqual([...NEWS_KINDS].sort());
  });
});

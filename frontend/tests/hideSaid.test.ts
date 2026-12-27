import { expect, test } from "vitest";
import { hideSaid } from "@/ui/features/mail/hideSaid";

const result = { undo: 1, folder: "Food" };

test("says how many moved, and what stayed and why", () => {
  expect(hideSaid({ ...result, emails: 12 }, "Shop", "Done")).toEqual({ title: "Done", description: "12 moved" });
  expect(hideSaid({ ...result, emails: 12, stayed: [{ conversations: 3, folder: "Money", why: "person" }] }, "Shop", "Done").description).toBe("12 moved. 3 stay in Money, where you put them");
});

test("never says done when nothing could move", () => {
  const said = hideSaid({ ...result, emails: 0, stayed: [{ conversations: 3, folder: "Shopping", why: "rule" }] }, "Shop", "Done");
  expect(said).toEqual({ title: "Can't move Shop", description: "3 stay in Shopping: a rule keeps them there", tone: "danger" });
});

test("nothing to move, such as only new mail, is simply done", () => {
  expect(hideSaid({ ...result, emails: 0 }, "Shop", "Done")).toEqual({ title: "Done" });
});

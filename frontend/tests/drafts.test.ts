import { describe, expect, it } from "vitest";
import type { Draft } from "@/ui/client/contracts.generated";
import { byConversation } from "@/ui/features/mail/DraftsScreen";

const draft = (id: number, thread_id: number | null) => ({ id, thread_id }) as Draft;

describe("Drafts", () => {
  it("has one line for each conversation, newest first, and new mail each on its own", () => {
    const groups = byConversation([draft(6, 1), draft(5, null), draft(4, 2), draft(3, 1), draft(2, null)]);
    expect(groups.map((group) => group.map((one) => one.id))).toEqual([[6, 3], [5], [4], [2]]);
  });
});

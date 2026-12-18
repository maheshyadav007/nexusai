import { describe, expect, it } from "vitest";
import { inlineMentions } from "@/ui/client/messageIdentity";

const owner = { source_person_id: "@mahesh.yadav:nexus.local", display_name: "Mahesh Yadav" };

describe("verified inline mentions", () => {
  it("displays the name at the exact handle position while retaining the user ID", () => {
    expect(inlineMentions("Hello @mahesh.yadav, please review", [owner])).toEqual([
      { text: "Hello " }, { text: "@Mahesh Yadav", userId: owner.source_person_id }, { text: ", please review" },
    ]);
  });
  it("requires structured identity and never matches names, partial handles or another server", () => {
    for (const text of ["@Mahesh", "@Mahesh Yadav", "@mahesh.yadav.evil", "@mahesh.yadav:elsewhere", "x@mahesh.yadav"]) {
      expect(inlineMentions(text, [owner])).toEqual([{ text }]);
    }
    expect(inlineMentions("@mahesh.yadav", [])).toEqual([{ text: "@mahesh.yadav" }]);
  });
  it("handles full IDs and repeated mentions without creating a separate label", () => {
    const result = inlineMentions(`${owner.source_person_id} and @mahesh.yadav`, [owner]);
    expect(result.filter(part => part.userId)).toEqual([
      { text: "@Mahesh Yadav", userId: owner.source_person_id },
      { text: "@Mahesh Yadav", userId: owner.source_person_id },
    ]);
  });
  it("does not choose between identical handles from different servers", () => {
    const other = { ...owner, source_person_id: "@mahesh.yadav:another.local" };
    expect(inlineMentions("@mahesh.yadav", [owner, other])).toEqual([{ text: "@mahesh.yadav" }]);
    expect(inlineMentions(owner.source_person_id, [owner, other])[0]?.userId).toBe(owner.source_person_id);
  });
});

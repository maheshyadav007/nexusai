import { describe, expect, it } from "vitest";
import type { MailCategory, MailRule } from "../ui/client/contracts.generated";
import { fillOf } from "../ui/features/mail/FoldersScreen";

const folder = { name: "Swarm", mode: "exact" } as MailCategory;
const rule = (name: string, category: string) => ({ name, actions: { category } }) as MailRule;

describe("fillOf", () => {
  it("names a folder filled by any rule as Rule, not only by its own", () => {
    expect(fillOf(folder, [rule("Sorted: Swarm: [Swarm]", "Swarm")])).toBe("folders.how.rule");
    expect(fillOf(folder, [rule("Category: Swarm", "Swarm")])).toBe("folders.how.rule");
    expect(fillOf(folder, [rule("Sorted: Other", "Other")])).toBe("folders.how.hand");
  });
});

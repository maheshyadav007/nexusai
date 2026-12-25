import { describe, expect, it } from "vitest";
import { plainText, tightCitations } from "../ui/client/plainText";

describe("plainText", () => {
  it("drops citation numbers and source markers, and nothing else", () => {
    // Seen 2026-11-27: a task's outcome showed "#cite-1" as words.
    expect(plainText("Filed the invoice [1](#cite-1) and told Priya [2](#cite-2).")).toBe("Filed the invoice and told Priya.");
    expect(plainText("Read [mail:123#m456] and [doc:m:12:2#p3], then [task:88].")).toBe("Read and, then.");
    expect(plainText('Due in 30 days [1](#cite-1-2), as agreed [doc:m:12:2#p3 "within 30 days"].')).toBe("Due in 30 days, as agreed.");
    expect(plainText("See [the guide](https://example.org) for more.")).toBe("See [the guide](https://example.org) for more.");
    expect(plainText("Nothing to change")).toBe("Nothing to change");
  });
});

it("a source number before a full stop leaves no gap", () => {
  expect(tightCitations("the Physical AI role [1](#cite-1).")).toBe("the Physical AI role[1](#cite-1).");
  expect(tightCitations("two of them [1](#cite-1) [2](#cite-2-1), then more")).toBe("two of them[1](#cite-1) [2](#cite-2-1), then more");
  expect(tightCitations("from Sara [1](#cite-1) today")).toBe("from Sara [1](#cite-1) today");
});

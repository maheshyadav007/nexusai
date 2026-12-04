import { describe, expect, it } from "vitest";
import { chatUrl, localFilePath } from "../ui/features/assistant/links";

describe("links in a reply", () => {
  it("open a file on this computer in NexusAI's reader", () => {
    const reader = (path: string) => `/documents/view?path=${encodeURIComponent(path)}`;
    expect(chatUrl("file:///Users/me/NexusAI/artifacts/incoming%20mail.html")).toBe(reader("/Users/me/NexusAI/artifacts/incoming mail.html"));
    expect(chatUrl("/Users/me/NexusAI/artifacts/report.html")).toBe(reader("/Users/me/NexusAI/artifacts/report.html"));
    expect(chatUrl("file:///C:/Users/me/NexusAI/documents/a.pdf")).toBe(reader("C:/Users/me/NexusAI/documents/a.pdf"));
    expect(chatUrl("C:\\Users\\me\\NexusAI\\documents\\a.pdf")).toBe(reader("C:\\Users\\me\\NexusAI\\documents\\a.pdf"));
  });

  it("keep web links and pages of the app as they are, and drop scripts", () => {
    expect(chatUrl("https://example.com/a?b=1")).toBe("https://example.com/a?b=1");
    expect(chatUrl("/matters?id=4")).toBe("/matters?id=4");
    expect(chatUrl("#cite-2")).toBe("#cite-2");
    expect(chatUrl("javascript:alert(1)")).toBe("");
    expect(localFilePath("/matters")).toBeNull();
  });
});

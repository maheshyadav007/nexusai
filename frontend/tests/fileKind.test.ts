import { describe, expect, it } from "vitest";
import { fileIcon } from "../ui/features/documents/fileKind";

describe("fileIcon", () => {
  it("picks the icon by what the file holds", () => {
    expect(fileIcon("Statement.PDF")).toBe("fileText");
    expect(fileIcon("photo.jpeg")).toBe("fileImage");
    expect(fileIcon("budget.xlsx")).toBe("fileTable");
    expect(fileIcon("incoming-mail.html")).toBe("fileCode");
    expect(fileIcon("bundle.zip")).toBe("fileArchive");
  });
  it("treats a name with no ending as text", () => {
    expect(fileIcon("README")).toBe("fileText");
    expect(fileIcon(".env")).toBe("fileText");
  });
});

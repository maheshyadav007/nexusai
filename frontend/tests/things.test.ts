import { describe, expect, it } from "vitest";
import { linksIn, lookOf } from "@/ui/features/assistant/thingLook";

describe("what's pasted in the box", () => {
  it("is links only when it's nothing but links", () => {
    expect(linksIn("https://contoso.example/a")).toEqual(["https://contoso.example/a"]);
    expect(linksIn(" https://a.example \n https://b.example/x?y=1 https://a.example")).toEqual(["https://a.example", "https://b.example/x?y=1"]);
    for (const words of ["", "see https://a.example", "contoso.example", "https://", "ftp://a.example/file"]) expect(linksIn(words)).toEqual([]);
  });
});

describe("how a thing shows", () => {
  const said = (ref: string, label: string, detail?: string) => { const { title, detail: line, look } = lookOf({ ref, label, ...(detail ? { detail } : {}) }); return [title, line, look.kind]; };
  it("says its name and who or where it's from", () => {
    expect(said("thread:4", "Quote", "Daniel Reyes")).toEqual(["Quote", "Daniel Reyes", "icon"]);
    expect(said("document:m:4:1", "Contoso contract.pdf")).toEqual(["Contoso contract", "PDF", "page"]);
    expect(said("document:u:3", "Budget 2027.xlsx")).toEqual(["Budget 2027", "Excel, uploaded", "table"]);
    expect(said("document:u:5", "Pasted screenshot 2026-12-26 14.03.07.png")).toEqual(["Screenshot", "Pasted", "picture"]);
    expect(said("room:2", "vendor-review", "Element")).toEqual(["vendor-review", "Element", "icon"]);
    expect(said("link:https://www.contoso.example/support", "Support plans")).toEqual(["Support plans", "contoso.example", "icon"]);
  });
});

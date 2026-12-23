import { describe, expect, it } from "vitest";
import type { MailCategory, McpConnection } from "../ui/client/contracts.generated";
import { accessBody, accessOf, countOn, isOn, sideRows, toggleFolder, toggleSide, type Access } from "../ui/features/addons/agentAccess";

const FIRST_ACCESS: Access = { all: { read: true, kept: false }, picked: new Set(), places: new Set() };

const folder = (name: string, parent: string | null = null, ai_reads = true) => ({ name, parent, ai_reads, source: "user", proposed: false, in_priority: false, count: 1 }) as MailCategory;
const ALL = [folder("PLM"), folder("Release", "PLM"), folder("Defects", "PLM"), folder("Old", "Defects"), folder("Swarm"), folder("HR", null, false), folder("Pay", "HR", false)];
const read = sideRows(ALL, "read");
const none: Access = { ...FIRST_ACCESS, all: { read: false, kept: false } };

describe("what another agent may read", () => {
  it("starts with everything Posty reads and nothing private", () => {
    expect(accessBody(FIRST_ACCESS, ALL)).toEqual({ all_read: true, folders: [], all_kept: false, kept_folders: [], places: [] });
  });

  it("sends a private folder only from the Kept private side", () => {
    const both = toggleFolder(toggleFolder(none, sideRows(ALL, "kept"), "kept", "HR"), read, "read", "Swarm");
    expect(accessBody(both, ALL)).toMatchObject({ all_read: false, folders: ["Swarm"], all_kept: false, kept_folders: ["HR"] });
  });

  it("brings what's inside a ticked folder", () => {
    const plm = toggleFolder(toggleFolder(none, read, "read", "Old"), read, "read", "PLM");
    expect(accessBody(plm, ALL).folders).toEqual(["PLM"]);
    expect(isOn(plm, read, "read", "Old")).toBe(true);
    expect(countOn(plm, read, "read")).toBe(4);
  });

  it("never widens when one is unticked inside something ticked", () => {
    const all = toggleFolder(FIRST_ACCESS, read, "read", "Old");
    expect(accessBody(all, ALL)).toMatchObject({ all_read: false, folders: ["Release", "Swarm"] });
    const plm = toggleFolder(toggleFolder(none, read, "read", "PLM"), read, "read", "Defects");
    expect(accessBody(plm, ALL).folders).toEqual(["Release"]);
  });

  it("ticks a whole side in place of its folders, and leaves the other side alone", () => {
    const kept = sideRows(ALL, "kept");
    const some = toggleFolder(toggleFolder(none, read, "read", "PLM"), kept, "kept", "Pay");
    expect(accessBody(toggleSide(some, read, "read"), ALL)).toMatchObject({ all_read: true, folders: [], kept_folders: ["Pay"] });
  });

  it("drops a folder moved to Kept private, as the server does", () => {
    const connection = { all_read: false, all_kept: false, folders: ["HR", "Swarm"], kept_folders: ["PLM"], places: ["sent"] } as unknown as McpConnection;
    expect(accessBody(accessOf(connection, ALL), ALL)).toEqual({ all_read: false, folders: ["PLM", "Swarm"], all_kept: false, kept_folders: [], places: ["sent"] });
  });
});

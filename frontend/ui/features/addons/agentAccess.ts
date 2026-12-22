import type { AddMcpConnection, MailCategory, McpConnection } from "@/ui/client/contracts.generated";
import { folderTree, keptFromAi, type TreeRow } from "@/ui/shell/customMail";

export type Side = "read" | "kept";
export type Place = McpConnection["places"][number];

/** Which mail another agent may read, as it's ticked. A folder named here brings those inside it. */
export interface Access {
  all: Readonly<Record<Side, boolean>>;
  picked: ReadonlySet<string>;
  places: ReadonlySet<Place>;
}

export const FIRST_ACCESS: Access = { all: { read: true, kept: false }, picked: new Set(), places: new Set() };

export function accessOf(connection: McpConnection, categories: readonly MailCategory[]): Access {
  const reads = new Set(categories.filter((item) => !keptFromAi(item)).map((item) => item.name));
  return {
    all: { read: connection.all_read, kept: connection.all_kept },
    // One shared while Posty read it isn't shared any more once it's Kept private.
    picked: new Set([...connection.folders.filter((name) => reads.has(name)), ...connection.kept_folders]),
    places: new Set(connection.places),
  };
}

/** What to send: each folder by the side it's on now, since the server refuses it from the other. */
export function accessBody(access: Access, categories: readonly MailCategory[]) {
  const named = (side: Side) => (access.all[side] ? [] : categories.filter((item) => access.picked.has(item.name) && keptFromAi(item) === (side === "kept")).map((item) => item.name));
  return { all_read: access.all.read, folders: named("read"), all_kept: access.all.kept, kept_folders: named("kept"), places: [...access.places] } satisfies Partial<AddMcpConnection>;
}

export const sideRows = (categories: readonly MailCategory[], side: Side): TreeRow[] => folderTree(categories, side === "kept");

/** The folders above a row, nearest first. */
function above(rows: readonly TreeRow[], name: string): string[] {
  const out: string[] = [];
  const at = rows.findIndex((row) => row.item.name === name);
  let depth = rows[at]?.depth ?? 0;
  for (let index = at - 1; index >= 0 && depth > 0; index -= 1) {
    const row = rows[index]!;
    if (row.depth < depth) {
      out.push(row.item.name);
      depth = row.depth;
    }
  }
  return out;
}

export function inside(rows: readonly TreeRow[], name: string): TreeRow[] {
  const at = rows.findIndex((row) => row.item.name === name);
  if (at < 0) return [];
  const end = rows.findIndex((row, index) => index > at && row.depth <= rows[at]!.depth);
  return rows.slice(at + 1, end < 0 ? undefined : end);
}

const directly = (rows: readonly TreeRow[], name: string | null) => {
  const under = name === null ? rows : inside(rows, name);
  return under.filter((row) => row.depth === (under[0]?.depth ?? 0)).map((row) => row.item.name);
};

export const isOn = (access: Access, rows: readonly TreeRow[], side: Side, name: string) =>
  access.all[side] || access.picked.has(name) || above(rows, name).some((up) => access.picked.has(up));

export function toggleSide(access: Access, rows: readonly TreeRow[], side: Side): Access {
  const picked = new Set(access.picked);
  for (const row of rows) picked.delete(row.item.name);
  return { ...access, all: { ...access.all, [side]: !access.all[side] }, picked };
}

/** Ticking a folder brings what's in it. Unticking one inside something ticked leaves the rest of
 *  that ticked, by name. */
export function toggleFolder(access: Access, rows: readonly TreeRow[], side: Side, name: string): Access {
  const picked = new Set(access.picked);
  if (!isOn(access, rows, side, name)) {
    for (const row of inside(rows, name)) picked.delete(row.item.name);
    picked.add(name);
    return { ...access, picked };
  }
  const path = [name, ...above(rows, name)];
  if (access.all[side]) for (const top of directly(rows, null)) picked.add(top);
  for (const up of path.slice(1).reverse()) if (picked.delete(up)) for (const child of directly(rows, up)) picked.add(child);
  picked.delete(name);
  return { ...access, all: { ...access.all, [side]: false }, picked };
}

export function togglePlace(access: Access, place: Place): Access {
  const places = new Set(access.places);
  if (!places.delete(place)) places.add(place);
  return { ...access, places };
}

export const countOn = (access: Access, rows: readonly TreeRow[], side: Side) => rows.filter((row) => isOn(access, rows, side, row.item.name)).length;

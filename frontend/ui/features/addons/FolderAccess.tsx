"use client";

import { useState, type ReactNode } from "react";
import type { MailCategory } from "@/ui/client/contracts.generated";
import { useLeadName } from "@/ui/client/home";
import { HoverMenu } from "@/ui/primitives/HoverMenu";
import { SearchField } from "@/ui/primitives/Page";
import { SheetOption } from "@/ui/primitives/StepSheet";
import type { TreeRow } from "@/ui/shell/customMail";
import { t, tn } from "@/ui/strings";
import { countOn, inside, isOn, sideRows, toggleFolder, togglePlace, toggleSide, type Access, type Place, type Side } from "./agentAccess";

const SIDES: readonly { side: Side; label: "nav.home.inbox" | "nav.home.kept" }[] = [{ side: "read", label: "nav.home.inbox" }, { side: "kept", label: "nav.home.kept" }];
const PLACE_LABEL = { sent: "nav.sent", drafts: "nav.drafts", archive: "nav.archive", spam: "nav.junk", trash: "nav.trash" } as const satisfies Record<Place, string>;
const PLACES: readonly Place[] = ["sent", "drafts"];
const MORE: readonly Place[] = ["archive", "spam", "trash"];

/** "Read by Posty, 3 folders, Sent": what's ticked, in a line. Empty when nothing is. */
export function accessWords(access: Access, categories: readonly MailCategory[], agent: string): string {
  const whole = SIDES.filter(({ side }) => access.all[side]).map(({ label }) => t(label, { agent }));
  const count = SIDES.reduce((sum, { side }) => sum + (access.all[side] ? 0 : countOn(access, sideRows(categories, side), side)), 0);
  return [...whole, ...(count ? [tn("outside.count", count)] : []), ...[...PLACES, ...MORE].filter((place) => access.places.has(place)).map((place) => t(PLACE_LABEL[place]))].join(", ");
}

/** The folders another agent may read, laid out as the sidebar has them: the homes and places in one
 *  short list, and each home's folders in a menu beside it, with a tick on every row. */
export function FolderAccess({ access, categories, onChange }: { access: Access; categories: readonly MailCategory[]; onChange: (next: Access) => void }) {
  const agent = useLeadName();
  const placeRow = (place: Place) => <SheetOption key={place} label={t(PLACE_LABEL[place])} picked={access.places.has(place)} multiple onPick={() => onChange(togglePlace(access, place))} />;
  const beside = (name: string) => t("outside.fold", { name });
  return (
    <div className="flex flex-col">
      {SIDES.map(({ side, label }) => {
        const name = t(label, { agent });
        const rows = sideRows(categories, side);
        const on = countOn(access, rows, side);
        const note = access.all[side] ? t("outside.all") : on ? t("outside.some", { on, count: rows.length }) : undefined;
        const row = <SheetOption label={name} picked={access.all[side]} some={on > 0} multiple opens={rows.length > 0} onPick={() => onChange(toggleSide(access, rows, side))} {...(note ? { note } : {})} />;
        return rows.length ? <HoverMenu key={side} row={row} label={beside(name)}>{() => <SideFolders side={side} rows={rows} access={access} onChange={onChange} />}</HoverMenu> : <div key={side}>{row}</div>;
      })}
      {PLACES.map(placeRow)}
      <HoverMenu row={<SheetOption label={t("nav.more")} multiple opens />} label={t("nav.more")}>{() => MORE.map(placeRow)}</HoverMenu>
    </div>
  );
}

/** One home's folders, folded as in the sidebar's own menu. */
function SideFolders({ side, rows, access, onChange }: { side: Side; rows: readonly TreeRow[]; access: Access; onChange: (next: Access) => void }) {
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const [search, setSearch] = useState("");
  const words = search.trim().toLocaleLowerCase();
  const folderRow = (row: TreeRow): ReactNode => {
    const { name } = row.item;
    const under = inside(rows, name);
    const on = isOn(access, rows, side, name);
    const some = under.filter((item) => isOn(access, rows, side, item.item.name)).length;
    const note = !under.length ? undefined : on ? t("outside.allOf", { count: under.length }) : some ? t("outside.some", { on: some, count: under.length }) : undefined;
    const shown = open.has(name);
    const toggle = () => setOpen((now) => { const next = new Set(now); if (!next.delete(name)) next.add(name); return next; });
    return (
      <div key={name}>
        <SheetOption label={name} picked={on} some={some > 0} multiple onPick={() => onChange(toggleFolder(access, rows, side, name))} {...(note ? { note } : {})} {...(under.length && !words ? { fold: { open: shown, toggle, label: t("outside.fold", { name }) } } : {})} />
        {under.length && shown && !words ? <div className="pl-5">{under.filter((item) => item.depth === row.depth + 1).map(folderRow)}</div> : null}
      </div>
    );
  };
  const found = words ? rows.filter((row) => row.item.name.toLocaleLowerCase().includes(words)) : rows.filter((row) => row.depth === 0);
  return (
    <>
      <div className="p-1"><SearchField wide label={t("outside.find")} value={search} onChange={setSearch} /></div>
      {found.map(folderRow)}
      {found.length ? null : <p className="px-3 py-2 text-sm text-ink-muted">{t("outside.noFolder")}</p>}
    </>
  );
}

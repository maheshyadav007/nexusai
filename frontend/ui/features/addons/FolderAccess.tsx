"use client";

import { useState, type ReactNode } from "react";
import type { MailCategory } from "@/ui/client/contracts.generated";
import { useLeadName } from "@/ui/client/home";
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

/** The folders another agent may read, folded as in the sidebar, each with a tick. */
export function FolderAccess({ access, categories, onChange }: { access: Access; categories: readonly MailCategory[]; onChange: (next: Access) => void }) {
  const agent = useLeadName();
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const [search, setSearch] = useState("");
  const words = search.trim().toLocaleLowerCase();
  const fits = (label: string) => label.toLocaleLowerCase().includes(words);
  const fold = (key: string, label: string) => ({
    open: open.has(key),
    label: t("outside.fold", { name: label }),
    toggle: () => setOpen((now) => { const next = new Set(now); if (!next.delete(key)) next.add(key); return next; }),
  });

  const folderRow = (side: Side, rows: readonly TreeRow[], row: TreeRow): ReactNode => {
    const { name } = row.item;
    const under = inside(rows, name);
    const on = isOn(access, rows, side, name);
    const some = under.filter((item) => isOn(access, rows, side, item.item.name)).length;
    const note = !under.length ? undefined : on ? t("outside.allOf", { count: under.length }) : some ? t("outside.some", { on: some, count: under.length }) : undefined;
    const option = <SheetOption label={name} picked={on} multiple indent onPick={() => onChange(toggleFolder(access, rows, side, name))} {...(note ? { note } : {})} {...(under.length && !words ? { fold: fold(`${side}:${name}`, name) } : {})} />;
    if (words || !under.length || !open.has(`${side}:${name}`)) return <div key={name}>{option}</div>;
    return (
      <div key={name}>
        {option}
        <div className="pl-5">{under.filter((item) => item.depth === row.depth + 1).map((item) => folderRow(side, rows, item))}</div>
      </div>
    );
  };
  const placeRow = (place: Place, indent = false) => <SheetOption key={place} label={t(PLACE_LABEL[place])} picked={access.places.has(place)} multiple indent={indent} onPick={() => onChange(togglePlace(access, place))} />;

  const groups = SIDES.map(({ side, label }) => {
    const name = t(label, { agent });
    const rows = sideRows(categories, side);
    const shown = words ? rows.filter((row) => fits(row.item.name)) : open.has(side) ? rows.filter((row) => row.depth === 0) : [];
    if (words && !shown.length && !fits(name)) return null;
    const on = countOn(access, rows, side);
    const note = access.all[side] ? t("outside.all") : on ? t("outside.some", { on, count: rows.length }) : undefined;
    return (
      <div key={side}>
        <SheetOption label={name} picked={access.all[side]} multiple onPick={() => onChange(toggleSide(access, rows, side))} {...(note ? { note } : {})} {...(rows.length && !words ? { fold: fold(side, name) } : {})} />
        {shown.map((row) => folderRow(side, rows, row))}
      </div>
    );
  }).filter(Boolean);
  const places = (words ? [...PLACES, ...MORE].filter((place) => fits(t(PLACE_LABEL[place]))) : PLACES).map((place) => placeRow(place));
  const more = fold("more", t("nav.more"));
  return (
    <div className="flex flex-col">
      <div className="pb-2"><SearchField wide label={t("outside.find")} value={search} onChange={setSearch} /></div>
      {groups}
      {places}
      {words ? null : <SheetOption label={t("nav.more")} multiple onPick={more.toggle} fold={more} />}
      {!words && more.open ? MORE.map((place) => placeRow(place, true)) : null}
      {words && !groups.length && !places.length ? <p className="px-3 py-2 text-sm text-ink-muted">{t("outside.noFolder")}</p> : null}
    </div>
  );
}

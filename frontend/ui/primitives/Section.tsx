"use client";

import { useEffect, useState, type ReactNode } from "react";
import appConfig from "@/app.config.json";
import { Icon } from "@/ui/icons";
import { t } from "@/ui/strings";
import { Turn } from "./Motion";
import { Pressable } from "./Pressable";

const FIRST = 5;

/** What this browser keeps about the page: which sections are folded, which options are on. */
const read = (): Record<string, boolean> => {
  try {
    return JSON.parse(localStorage.getItem(appConfig.storageKeys.sections) ?? "{}") as Record<string, boolean>;
  } catch {
    // A blocked or broken store only means the page opens as new.
    return {};
  }
};

/** A yes or no about a page that's remembered in this browser. */
export function useRemembered(id: string, initial: boolean): [boolean, (value: boolean) => void] {
  const [value, setValue] = useState(initial);
  useEffect(() => setValue(read()[id] ?? initial), [id, initial]);
  return [value, (next) => {
    setValue(next);
    try {
      localStorage.setItem(appConfig.storageKeys.sections, JSON.stringify({ ...read(), [id]: next }));
    } catch {
      // As above.
    }
  }];
}

/** A titled group on a page. The title stays on the page's left edge and what's under it starts a
 *  step in, so the two read apart (2026-12-25). With `fold` its name folds it away, remembered by
 *  that id; folded, it says how many there are. `heading` wraps the title, such as in a right-click
 *  menu; `mark` is shown beside a folded one, for news inside it. `compact` is the same for a list in a popover: smaller, and a
 *  group rather than a landmark, since the page beneath may have sections with the same names. */
export function Section({ title, count, end, heading, fold, folded = false, mark, compact = false, children }: { title: string; count?: number | undefined; end?: ReactNode; heading?: (title: ReactNode) => ReactNode; fold?: string; folded?: boolean; mark?: ReactNode; compact?: boolean; children: ReactNode }) {
  const [open, setOpen] = useRemembered(fold ?? "", !folded);
  const shown = !fold || open;
  const number = count === undefined || (fold && open) ? null : <span className="font-sans text-md tabular-nums text-ink-muted">{count}</span>;
  const Heading = compact ? "h3" : "h2";
  const name = (
    <Heading className={`font-serif text-ink-primary ${compact ? "text-lg" : "text-xl"}`}>
      {fold ? (
        <Pressable aria-expanded={open} onClick={() => setOpen(!open)} className="group/fold relative flex h-control items-center gap-2 rounded-sm">
          {/* In the margin before the name, so every arrow on a page is in one place, whatever the
              name's length, and always there to see (2026-12-26). */}
          <span className="absolute -left-4 text-ink-muted transition-colors duration-fast group-hover/fold:text-ink-primary"><Turn open={open}><Icon name="chevronRight" className="h-3 w-3" /></Turn></span>
          {title}
          {number}
          {open ? null : mark}
        </Pressable>
      ) : <span className="flex items-baseline gap-2">{title}{number}</span>}
    </Heading>
  );
  if (compact) {
    return (
      <div role="group" aria-label={title} className="flex flex-col">
        {/* The arrow stands in this margin, and the rows' icons under the name. */}
        <div className="flex min-h-control items-center pl-5 pr-3">{name}</div>
        {shown ? <div className="ml-2">{children}</div> : null}
      </div>
    );
  }
  return (
    <section aria-label={title} className="flex flex-col gap-1">
      <div className="flex min-h-control items-center justify-between gap-3 px-3">
        {heading ? heading(name) : name}
        {end}
      </div>
      {shown ? <div className="ml-5">{children}</div> : null}
    </section>
  );
}

export function Fold({ open, onToggle, children }: { open: boolean; onToggle: () => void; children: ReactNode }) {
  return (
    <Pressable aria-expanded={open} onClick={onToggle} className="flex h-control items-center gap-2 rounded-md text-md tabular-nums text-ink-muted transition-colors duration-fast hover:text-ink-primary">
      {children}
      <Turn open={open}><Icon name="chevronRight" className="h-3 w-3" /></Turn>
    </Pressable>
  );
}

/** The first few rows, the rest behind one line. */
export function Folded<T>({ rows, first = FIRST, children }: { rows: readonly T[]; first?: number; children: (row: T) => ReactNode }) {
  const [open, setOpen] = useState(false);
  // One hidden row would take the line that hides it.
  const rest = rows.length - first > 1 ? rows.length - first : 0;
  return (
    <>
      <ul className="flex flex-col">{(open || !rest ? rows : rows.slice(0, first)).map(children)}</ul>
      {rest ? <div className="px-3"><Fold open={open} onToggle={() => setOpen(!open)}>{open ? t("routines.fewer") : t("routines.more", { count: rest })}</Fold></div> : null}
    </>
  );
}

"use client";

import { createContext, useContext, type ReactNode } from "react";
import { Icon } from "@/ui/icons";

// A page shown inside another (a Back office section) drops its own frame and title: the outer
// page and its section list already say where you are.
const Embedded = createContext(false);

export function EmbeddedPage({ children }: { children: ReactNode }) {
  return <Embedded.Provider value>{children}</Embedded.Provider>;
}

export function useEmbedded(): boolean {
  return useContext(Embedded);
}

/** Every page's column: one width, centred, the same space around it (2026-12 look: one template).
 *  `fill` makes it the window's height with no scroll of its own: a part inside scrolls instead,
 *  so what's above and below it stays put (Today, 2026-12-05). */
/** `workspace` is a tool, not a read: the whole window, edge to edge, no title block; its one header
 *  row is the Tabs `bar` (Agents, 2026-12-13). */
export function Page({ children, wide = false, fill = false, workspace = false, label, className = "" }: { children: ReactNode; wide?: boolean; fill?: boolean; workspace?: boolean; label?: string; className?: string }) {
  const embedded = useEmbedded();
  // A named page is a region, so its name means something to a screen reader; unnamed, a plain box.
  const Box = label ? "section" : "div";
  if (embedded) return <Box aria-label={label} className={`flex min-w-0 flex-col gap-6 ${className}`}>{children}</Box>;
  if (workspace) return <Box data-page aria-label={label} className={`flex h-full min-h-0 w-full flex-col overflow-hidden ${className}`}>{children}</Box>;
  return (
    <Box data-page aria-label={label} className={`mx-auto flex w-full flex-col gap-6 px-7 pt-7 ${fill ? "h-full min-h-0 overflow-hidden" : "pb-7"} ${wide ? "max-w-page" : "max-w-content"} ${className}`}>
      {children}
    </Box>
  );
}

/** A workspace's one header row: its name small, what goes beside it, actions at the end, a rule under. */
export function PageBar({ title, children, end }: { title?: ReactNode; children?: ReactNode; end?: ReactNode }) {
  return (
    <div className="flex shrink-0 items-center gap-4 border-b border-line-subtle px-6 py-2">
      {typeof title === "string" ? <h1 className="font-serif text-xl text-ink-primary">{title}</h1> : title}
      {children}
      {end ? <div className="ml-auto flex shrink-0 items-center gap-2">{end}</div> : null}
    </div>
  );
}

/** Search on the left, one filter switcher on the right, at most one quiet extra beside it. */
export function PageToolbar({ search, filters, extra }: { search?: ReactNode; filters?: ReactNode; extra?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      {search ? <div className="min-w-0 flex-1">{search}</div> : null}
      <div className="ml-auto flex flex-wrap items-center gap-2">
        {extra}
        {filters}
      </div>
    </div>
  );
}

/** The toolbar's search box: a field with its icon, as every page has it. */
export function SearchField({ value, onChange, label, placeholder }: { value: string; onChange: (value: string) => void; label: string; placeholder?: string }) {
  return (
    <label className="flex max-w-popover items-center gap-2 rounded-md bg-surface-raised px-3 py-2 text-md text-ink-muted shadow-raised focus-within:text-ink-primary">
      <Icon name="search" />
      <span className="sr-only">{label}</span>
      <input type="search" value={value} onChange={(event) => onChange(event.target.value)} placeholder={placeholder ?? label} className="min-w-0 flex-1 bg-transparent text-ink-primary outline-none placeholder:text-ink-muted" />
    </label>
  );
}

/** A list beside the detail of what's chosen in it, split by one line. */
export function ListDetail({ list, detail }: { list: ReactNode; detail: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-wrap gap-6">
      <div className="w-mail-list max-w-full shrink-0">{list}</div>
      <div className="min-w-0 flex-1 border-l border-line-subtle pl-6">{detail}</div>
    </div>
  );
}

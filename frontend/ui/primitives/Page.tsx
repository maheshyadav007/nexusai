"use client";

import { Children, createContext, isValidElement, useContext, useState, type ReactNode } from "react";
import { Icon } from "@/ui/icons";
import { Input } from "./Input";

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
  const column = `mx-auto flex w-full flex-col gap-6 px-7 ${fill ? "min-h-0 flex-1 overflow-hidden" : "pb-7"} ${wide ? "max-w-page" : "max-w-content"} ${className}`;
  // A page that starts with its header gets the one header row every page has, edge to edge above
  // its column, at the same place as a workspace's (2026-12-14: one header everywhere).
  const [first, ...rest] = Children.toArray(children);
  if (isValidElement(first) && first.type === PageHeader) {
    return (
      <Box data-page aria-label={label} className={`flex w-full flex-col ${fill ? "h-full min-h-0 overflow-hidden" : ""}`}>
        {first}
        <div className={`${column} pt-6`}>{rest}</div>
      </Box>
    );
  }
  return <Box data-page aria-label={label} className={`${column} pt-7 ${fill ? "h-full" : ""}`}>{children}</Box>;
}

/** A page's name, a few words on what's here (a count), and its actions, in the one header row.
 *  Inside another page only the actions stay. `rename`: the name is the person's to change, by
 *  clicking it. */
export function PageHeader({ title, summary, action, rename }: { title: string; summary?: ReactNode; action?: ReactNode; rename?: { label: string; save: (name: string) => void } }) {
  const embedded = useEmbedded();
  if (embedded) return action ? <div className="flex justify-end">{action}</div> : null;
  return (
    <PageBar
      title={
        <div className="flex min-w-0 items-baseline gap-3">
          {rename ? <Renamed title={title} {...rename} /> : <h1 className="shrink-0 font-serif text-xl text-ink-primary">{title}</h1>}
          {summary ? <p className="min-w-0 truncate font-sans text-md tabular-nums text-ink-muted">{summary}</p> : null}
        </div>
      }
      {...(action ? { end: action } : {})}
    />
  );
}

/** A page's name that becomes a field when clicked. Enter or leaving it saves, Escape keeps the old. */
function Renamed({ title, label, save }: { title: string; label: string; save: (name: string) => void }) {
  const [name, setName] = useState<string | null>(null);
  const done = () => {
    const clean = (name ?? "").trim().replace(/\s+/g, " ");
    if (clean && clean !== title) save(clean);
    setName(null);
  };
  if (name !== null) return <Input autoFocus aria-label={label} value={name} maxLength={64} onFocus={(event) => event.target.select()} onChange={(event) => setName(event.target.value)} onBlur={done} onKeyDown={(event) => { if (event.key === "Enter") done(); if (event.key === "Escape") setName(null); }} />;
  return (
    <h1 className="min-w-0 font-serif text-xl text-ink-primary">
      <button type="button" title={label} onClick={() => setName(title)} className="focus-ring group flex max-w-full items-center gap-2 rounded-sm text-left">
        <span className="truncate">{title}</span>
        <Icon name="edit" aria-hidden className="h-4 w-4 shrink-0 text-ink-muted opacity-0 transition-opacity duration-fast group-hover:opacity-100 group-focus-visible:opacity-100" />
      </button>
    </h1>
  );
}

/** A workspace's one header row: its name small, what goes beside it, actions at the end, a rule under. */
export function PageBar({ title, children, end }: { title?: ReactNode; children?: ReactNode; end?: ReactNode }) {
  return (
    <header className="flex min-h-header shrink-0 items-center gap-4 border-b border-line-subtle px-6">
      {typeof title === "string" ? <h1 className="font-serif text-xl text-ink-primary">{title}</h1> : title}
      {children}
      {end ? <div className="ml-auto flex shrink-0 items-center gap-2">{end}</div> : null}
    </header>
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
export function SearchField({ value, onChange, label, placeholder, wide = false }: { wide?: boolean; value: string; onChange: (value: string) => void; label: string; placeholder?: string }) {
  return (
    <label className={`flex h-control ${wide ? "w-full" : "w-field"} max-w-full items-center gap-2 rounded-md border border-line-subtle focus-within:border-line-strong bg-surface-raised px-3 text-md text-ink-muted focus-within:text-ink-primary`}>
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

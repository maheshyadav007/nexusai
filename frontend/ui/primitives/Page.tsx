"use client";

import { Children, createContext, isValidElement, useContext, useRef, useState, type ReactNode } from "react";
import { Icon } from "@/ui/icons";
import { Checkbox } from "./Checkbox";
import { ContextMenu } from "./ContextMenu";
import { IconButton } from "./IconButton";
import { Input } from "./Input";
import type { MenuItem } from "./menuItems";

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
      <Box data-page aria-label={label} className="page-frame">
        {first}
        {fill ? <div className={`${column} pt-6`}>{rest}</div> : <PageBody><div className={`${column} pt-6`}>{rest}</div></PageBody>}
      </Box>
    );
  }
  return <Box data-page aria-label={label} className={`${column} pt-7 ${fill ? "h-full" : ""}`}>{children}</Box>;
}

/** What scrolls on a page: everything under its header, so the scrollbar starts there too and not
 *  beside the page's name (2026-12-26). Its page is a `page-frame`. */
export function PageBody({ children }: { children: ReactNode }) {
  return <div data-page-body className="page-body min-h-0 flex-1 overflow-y-auto">{children}</div>;
}

/** A page's name, its views right after it, a few words on what's here (a count), and its actions, in
 *  the one header row. The actions keep one order: search, filter or options, and adding last.
 *  Inside another page only the views and actions stay. `rename`: the name is the person's to
 *  change, by clicking it. `menu`: what can be done with the page's subject, on right-click on its name. */
export function PageHeader({ title, views, summary, action, rename, menu = [] }: { title: string; views?: ReactNode; summary?: ReactNode; action?: ReactNode; rename?: { label: string; save: (name: string) => void }; menu?: readonly MenuItem[] }) {
  const embedded = useEmbedded();
  if (embedded) return views || action ? <div className="flex items-center gap-4">{views}<div className="ml-auto flex items-center gap-1">{action}</div></div> : null;
  return (
    <PageBar
      title={
        <ContextMenu items={menu}>
          <div className="flex min-w-0 items-baseline gap-3">
            {rename ? <Renamed title={title} {...rename} /> : <h1 className="shrink-0 font-serif text-xl text-ink-primary">{title}</h1>}
            {summary ? <p className="min-w-0 truncate font-sans text-md tabular-nums text-ink-muted">{summary}</p> : null}
          </div>
        </ContextMenu>
      }
      {...(action ? { end: action } : {})}
    >
      {views}
    </PageBar>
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

/** The one header row (2026-12-25), the same on every page: its name, what goes beside it, actions at
 *  the end, a rule under. It lines up with the sidebar's buttons and the chat's header, so one line
 *  runs across the window, and it stays while what's under it scrolls. */
export function PageBar({ title, children, end }: { title?: ReactNode; children?: ReactNode; end?: ReactNode }) {
  return (
    <header data-testid="page-bar" className="beside-sidebar-buttons flex h-header shrink-0 items-center gap-4 border-b border-line-subtle bg-surface-page px-4">
      {typeof title === "string" ? <h1 className="shrink-0 font-serif text-xl text-ink-primary">{title}</h1> : title}
      {children}
      {end ? <div className="-mr-2 ml-auto flex shrink-0 items-center gap-1">{end}</div> : null}
    </header>
  );
}

/** In place of the page's header while rows are ticked: how many, and what can be done to all of them. */
export function SelectionBar({ label, count, all, allLabel, onAll, clearLabel, onClear, children, actions }: { label: string; count: string; all: boolean; allLabel: string; onAll: () => void; clearLabel: string; onClear: () => void; children?: ReactNode; actions: ReactNode }) {
  return (
    <div role="toolbar" aria-label={label} className="beside-sidebar-buttons flex h-header shrink-0 items-center justify-between gap-2 border-b border-line-subtle pl-3 pr-2">
      <span className="flex min-w-0 items-center gap-2 text-md font-medium text-ink-primary">
        <Checkbox label={allLabel} hideLabel checked={all} onChange={(checked) => (checked ? onAll() : onClear())} />
        <span className="tabular-nums">{count}</span>
      </span>
      {children}
      <span className="flex shrink-0 items-center">
        {actions}
        <IconButton icon="close" label={clearLabel} onClick={onClear} />
      </span>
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

/** Search in the header row: an icon until it's needed, then a field in its place, open while it
 *  holds words. Escape clears it and puts it away. */
export function HeaderSearch({ value, onChange, label, placeholder }: { value: string; onChange: (value: string) => void; label: string; placeholder?: string }) {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  if (!open && !value) return <IconButton ref={button} icon="search" label={label} onClick={() => setOpen(true)} />;
  const close = () => {
    onChange("");
    setOpen(false);
    requestAnimationFrame(() => button.current?.focus());
  };
  return (
    <span
      onBlur={() => setOpen(false)}
      onKeyDown={(event) => { if (event.key !== "Escape") return; event.preventDefault(); event.stopPropagation(); close(); }}
    >
      <SearchField autoFocus={open} label={label} value={value} onChange={onChange} {...(placeholder ? { placeholder } : {})} />
    </span>
  );
}

/** The toolbar's search box: a field with its icon, as every page has it. */
export function SearchField({ value, onChange, label, placeholder, wide = false, autoFocus = false }: { wide?: boolean; autoFocus?: boolean; value: string; onChange: (value: string) => void; label: string; placeholder?: string }) {
  return (
    <label className={`flex h-control ${wide ? "w-full" : "w-field"} max-w-full items-center gap-2 rounded-md border border-line-subtle focus-within:border-line-strong bg-surface-raised px-3 text-md text-ink-muted focus-within:text-ink-primary`}>
      <Icon name="search" />
      <span className="sr-only">{label}</span>
      <input autoFocus={autoFocus} type="search" value={value} onChange={(event) => onChange(event.target.value)} placeholder={placeholder ?? label} className="min-w-0 flex-1 bg-transparent text-ink-primary outline-none placeholder:text-ink-muted" />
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

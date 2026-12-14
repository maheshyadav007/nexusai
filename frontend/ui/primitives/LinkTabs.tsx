"use client";

import Link from "next/link";
import { type DragEvent, useId, useLayoutEffect, useRef, useState } from "react";
import { Icon } from "../icons";
import { Menu, type MenuItem } from "./Menu";
import { ActiveMark } from "./Motion";
import { t } from "@/ui/strings";

export interface LinkTab {
  href: string;
  label: string;
  /** Unread, shown quietly after the label; 0 shows nothing. */
  count?: number;
  active: boolean;
}

const TAB = {
  md: "h-control px-3 text-md",
  sm: "h-5 px-2 text-sm",
} as const;

/** A row of places to go, as tabs: as many as fit in view, the rest in a "more" menu. The one
 *  you're on always stays in view. Links, not panels, since each tab is a page of its own. */
/** Tabs something can be dropped on: which accept what's being dragged, and what a drop does. */
export interface TabDrop {
  accepts: (href: string, event: DragEvent) => boolean;
  drop: (href: string, event: DragEvent) => void;
}

export function LinkTabs({ label, tabs, more, extra = [], onPick, size = "md", end, drop }: { label: string; tabs: readonly LinkTab[]; more: (count: number) => string; extra?: readonly MenuItem[]; onPick: (href: string) => void; size?: keyof typeof TAB; end?: React.ReactNode; drop?: TabDrop }) {
  const [over, setOver] = useState<string | null>(null);
  const group = useId();
  const visible = useFit(tabs.length, tabs.map((tab) => `${tab.label}${tab.count ?? ""}`).join("|"));
  const shown = tabs.slice(0, visible.count);
  const active = tabs.findIndex((tab) => tab.active);
  // The current tab never hides in the menu: it takes the last place in view.
  if (active >= visible.count && shown.length) shown[shown.length - 1] = tabs[active] as LinkTab;
  const rest = tabs.filter((tab) => !shown.includes(tab));
  const items: MenuItem[] = [
    ...rest.map((tab) => ({ id: tab.href, label: tab.label, ...(tab.count ? { hint: String(tab.count) } : {}), onSelect: () => onPick(tab.href) })),
    ...extra.map((item, index) => (index === 0 && rest.length ? { ...item, divider: true } : item)),
  ];
  return (
    <nav ref={visible.box} aria-label={label} className="relative flex min-w-0 items-center gap-1">
      {/* Every tab, out of sight, to measure how many fit. */}
      <ul ref={visible.ruler} aria-hidden className="pointer-events-none invisible absolute left-0 top-0 flex items-center gap-1">
        {tabs.map((tab) => <li key={tab.href} className={`inline-flex items-center gap-1 rounded-md ${TAB[size]}`}><span className="whitespace-nowrap">{tab.label}</span>{tab.count ? <span className="text-sm">{tab.count}</span> : null}</li>)}
        <li data-more className={`inline-flex items-center gap-1 ${TAB[size]}`}>{more(tabs.length)}<Icon name="chevronDown" className="h-3 w-3" /></li>
      </ul>
      <ul className="flex min-w-0 items-center gap-1">
        {shown.map((tab) => (
          <li key={tab.href} className="shrink-0">
            <Link
              href={tab.href}
              aria-current={tab.active ? "page" : undefined}
              {...(drop ? {
                onDragOver: (event: DragEvent) => { if (drop.accepts(tab.href, event)) { event.preventDefault(); setOver(tab.href); } },
                onDragLeave: () => setOver((current) => (current === tab.href ? null : current)),
                onDrop: (event: DragEvent) => { if (!drop.accepts(tab.href, event)) return; event.preventDefault(); setOver(null); drop.drop(tab.href, event); },
              } : {})}
              data-drop-over={over === tab.href || undefined}
              className={`focus-ring relative inline-flex items-center gap-1 rounded-md ${TAB[size]} transition-colors duration-fast ${over === tab.href ? "bg-selected text-ink-primary ring-1 ring-accent-fill" : tab.active ? "text-ink-primary" : "text-ink-secondary hover:bg-hover hover:text-ink-primary"}`}
            >
              {tab.active ? <ActiveMark group={group} /> : null}
              <span className="relative whitespace-nowrap">{tab.label}</span>
              {tab.count ? <span className="relative text-sm tabular-nums text-ink-muted">{tab.count}</span> : null}
            </Link>
          </li>
        ))}
      </ul>
      {items.length ? (
        <Menu
          label={more(rest.length)}
          items={items}
          trigger={
            // With every tab in view it's only a chevron, so it says what it is.
            <button type="button" {...(rest.length ? {} : { "aria-label": t("nav.more") })} className={`focus-ring inline-flex shrink-0 items-center gap-1 rounded-md ${TAB[size]} text-ink-secondary transition-colors duration-fast hover:bg-hover hover:text-ink-primary`}>
              {rest.length ? more(rest.length) : null}
              <Icon name="chevronDown" className="h-3 w-3" />
            </button>
          }
        />
      ) : null}
      {end ? <span className="ml-auto shrink-0">{end}</span> : null}
    </nav>
  );
}

/** How many tabs fit in the row beside the "more" button, kept right as the row is resized. */
function useFit(total: number, words: string) {
  const box = useRef<HTMLElement>(null);
  const ruler = useRef<HTMLUListElement>(null);
  const [count, setCount] = useState(total);
  useLayoutEffect(() => {
    const row = box.current;
    const marks = ruler.current;
    if (!row || !marks) return;
    const fit = () => {
      const items = [...marks.children] as HTMLElement[];
      const moreWidth = items.at(-1)?.offsetWidth ?? 0;
      const gap = parseFloat(getComputedStyle(marks).columnGap) || 0;
      const room = row.clientWidth;
      let used = 0;
      let fits = 0;
      for (const [index, item] of items.slice(0, -1).entries()) {
        used += item.offsetWidth + (index ? gap : 0);
        const left = total - index - 1;
        if (used + (left ? gap + moreWidth : 0) > room) break;
        fits = index + 1;
      }
      setCount(Math.max(1, fits));
    };
    fit();
    const watch = new ResizeObserver(fit);
    watch.observe(row);
    return () => watch.disconnect();
  }, [total, words]);
  return { box, ruler, count };
}

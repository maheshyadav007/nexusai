"use client";

import * as RadixTabs from "@radix-ui/react-tabs";
import { useId, useState, type ReactNode } from "react";
import { ActiveMark } from "./Motion";
import { PageBar } from "./Page";

export interface TabItem {
  value: string;
  label: string;
  content: ReactNode;
}

/** Keeps its own place, or follows `value` and reports changes, when the page owns it (a URL). */
/** `fill` passes the page's height down to the open tab, for a page that scrolls inside (Page `fill`). */
/** `bar` puts the tabs in a workspace's one header row: a title before them, actions after, a rule
 *  under; the open tab then sits flush below it and pads itself. */
export function Tabs({ label, tabs, defaultValue, value, onValueChange, fill = false, bar, line = false }: { line?: boolean; label: string; tabs: readonly TabItem[]; defaultValue?: string; value?: string; onValueChange?: (value: string) => void; fill?: boolean; bar?: { lead?: ReactNode; end?: ReactNode } }) {
  const [own, setOwn] = useState(defaultValue ?? tabs[0]?.value ?? "");
  const current = value ?? own;
  const setCurrent = (next: string) => {
    setOwn(next);
    onValueChange?.(next);
  };
  const group = useId();
  const list = (
    <RadixTabs.List aria-label={label} className={line ? "flex h-control shrink-0 items-stretch gap-6 border-b border-line-subtle" : "inline-flex h-control shrink-0 items-stretch gap-px rounded-md bg-surface-sunken p-px"}>
      {tabs.map((tab) => (
        <RadixTabs.Trigger key={tab.value} value={tab.value} className={line ? "focus-ring -mb-px flex items-center whitespace-nowrap border-b-2 border-transparent text-md text-ink-secondary transition-colors duration-fast hover:text-ink-primary data-[state=active]:border-ink-primary data-[state=active]:font-medium data-[state=active]:text-ink-primary" : "focus-ring relative flex items-center whitespace-nowrap rounded-md px-3 text-md text-ink-secondary transition-colors duration-fast hover:text-ink-primary data-[state=active]:font-medium data-[state=active]:text-ink-primary"}>
          {current === tab.value && !line ? <ActiveMark group={group} /> : null}
          <span className="relative">{tab.label}</span>
        </RadixTabs.Trigger>
      ))}
    </RadixTabs.List>
  );
  return (
    <RadixTabs.Root value={current} onValueChange={setCurrent} className={fill ? "fill-column" : undefined}>
      {bar ? <PageBar title={bar.lead} end={bar.end}>{list}</PageBar> : list}
      {tabs.map((tab) => (
        <RadixTabs.Content key={tab.value} value={tab.value} className={`focus-ring text-md text-ink-secondary ${bar ? "" : "pt-4"} ${fill ? "fill-column data-[state=inactive]:hidden" : ""}`}>
          {tab.content}
        </RadixTabs.Content>
      ))}
    </RadixTabs.Root>
  );
}

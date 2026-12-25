"use client";

import * as RadixPopover from "@radix-ui/react-popover";
import type { ReactNode } from "react";

const SIZES = {
  default: "w-popover p-4",
  // A list to pick from, such as the conversation switcher: wider, with its rows to the edges.
  menu: "w-menu overflow-hidden p-0",
  // Room for a whole panel, such as everything waiting for the person, scrolling inside.
  // Never taller than the room on the side it opens to, so a long list scrolls instead of running off the screen.
  panel: "w-dialog max-h-popover-fit overflow-y-auto p-3",
  // A short list to tick from, such as a filter's tags: a menu's width, scrolling inside.
  pick: "w-menu-min max-h-popover-fit overflow-y-auto p-1",
  // The same for longer names with a count at the end, as a home's folders.
  folders: "w-popover max-h-popover-fit overflow-y-auto p-1",
} as const;

/** tone "island": the black of the island it opens from, for the island's own panel. */
export function Popover({ trigger, label, children, align = "end", size = "default", open, onOpenChange, tone }: { trigger: ReactNode; label: string; children: ReactNode; align?: "start" | "center" | "end"; size?: keyof typeof SIZES; open?: boolean; onOpenChange?: (open: boolean) => void; tone?: "island" }) {
  return (
    <RadixPopover.Root {...(open === undefined ? {} : { open })} {...(onOpenChange ? { onOpenChange } : {})}>
      <RadixPopover.Trigger asChild>{trigger}</RadixPopover.Trigger>
      <RadixPopover.Portal>
        <RadixPopover.Content onOpenAutoFocus={(event) => { event.preventDefault(); (event.currentTarget as HTMLElement).focus(); }} aria-label={label} align={align} sideOffset={8} collisionPadding={16} className={`focus-ring z-float max-w-full from-trigger animate-pop-in rounded-lg data-[state=closed]:animate-pop-out border border-line-subtle bg-surface-raised text-ink-primary shadow-overlay ${SIZES[size]} ${tone === "island" ? "nx-island" : ""}`}>
          {children}
        </RadixPopover.Content>
      </RadixPopover.Portal>
    </RadixPopover.Root>
  );
}

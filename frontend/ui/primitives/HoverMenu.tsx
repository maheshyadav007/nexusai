"use client";

import * as RadixPopover from "@radix-ui/react-popover";
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

// A pause before opening, so passing over a row doesn't flash its menu; a longer one before
// closing, so the pointer can cross the gap into the menu.
const OPEN_MS = 150;
const CLOSE_MS = 250;

/** A menu that opens beside its row on hover, on focus with the right arrow, or on a click of the
 *  row's own arrow, and stays open while the pointer is in it. It floats outside the sidebar, so a
 *  scrolling sidebar never clips it, and the sidebar itself never grows (2026-12 look). */
export function HoverMenu({ row, label, children }: { row: ReactNode; label: string; children: (close: () => void) => ReactNode }) {
  const [open, setOpen] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const content = useRef<HTMLDivElement>(null);
  const later = (next: boolean, wait: number) => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setOpen(next), wait);
  };
  const close = () => { if (timer.current) clearTimeout(timer.current); setOpen(false); };
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "ArrowRight") return;
    event.preventDefault();
    setOpen(true);
    // Into the menu, at its first entry, once it's there.
    requestAnimationFrame(() => content.current?.querySelector<HTMLElement>("a, button")?.focus());
  };
  return (
    <RadixPopover.Root open={open} onOpenChange={setOpen}>
      <RadixPopover.Anchor asChild>
        <div onMouseEnter={() => later(true, OPEN_MS)} onMouseLeave={() => later(false, CLOSE_MS)} onKeyDown={onKeyDown} data-menu-open={open || undefined}>
          {row}
        </div>
      </RadixPopover.Anchor>
      <RadixPopover.Portal>
        <RadixPopover.Content
          ref={content}
          side="right"
          align="start"
          sideOffset={8}
          collisionPadding={16}
          aria-label={label}
          onOpenAutoFocus={(event) => event.preventDefault()}
          onMouseEnter={() => later(true, 0)}
          onMouseLeave={() => later(false, CLOSE_MS)}
          onKeyDown={(event) => { if (event.key === "ArrowLeft") close(); }}
          className="focus-ring z-float flex max-h-modal-height w-popover flex-col overflow-y-auto rounded-lg border border-line-subtle bg-surface-raised p-1 text-ink-primary shadow-overlay animate-pop-in data-[state=closed]:animate-pop-out"
        >
          {children(close)}
        </RadixPopover.Content>
      </RadixPopover.Portal>
    </RadixPopover.Root>
  );
}

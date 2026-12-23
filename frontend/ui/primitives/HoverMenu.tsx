"use client";

import * as RadixPopover from "@radix-ui/react-popover";
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

// A pause before opening, so passing over a row doesn't flash its menu; a longer one before
// closing, so the pointer can cross the gap into the menu.
const OPEN_MS = 150;
const CLOSE_MS = 250;
// After a right-click, how long this menu keeps out of the way of the row's own menu.
const BLOCK_MS = 600;

/** A menu that opens beside its row on hover, on focus with the right arrow, or on a click of the
 *  row's own arrow, and stays open while the pointer is in it. It floats outside the sidebar, so a
 *  scrolling sidebar never clips it, and the sidebar itself never grows (2026-12 look). */
export function HoverMenu({ row, label, children }: { row: ReactNode; label: string; children: (close: () => void) => ReactNode }) {
  const [open, setOpen] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const content = useRef<HTMLDivElement>(null);
  // Never opened over a dialog that has the screen, nor beside a right-click menu that's open.
  const free = () => !document.body.hasAttribute("data-scroll-locked") && !document.querySelector('[role="menu"][data-state="open"]');
  const later = (next: boolean, wait: number) => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      timer.current = null;
      // Opens only when no dialog has the screen; one already open stays (its dialog may be showing).
      setOpen((current) => next && (current || free()));
    }, wait);
  };
  const close = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    setOpen(false);
  };
  // A right-click opens the row's own menu; this one stays shut a moment so the two never show
  // together. Pointing at the row again (moving over it) opens it as usual.
  const blockedUntil = useRef(0);
  const enter = () => { if (Date.now() >= blockedUntil.current && !open) later(true, OPEN_MS); };
  const leave = () => later(false, CLOSE_MS);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  // A dialog takes the screen. This menu floats above dialogs, so while one is open it stays out of
  // sight and out of the way (CSS, data-hover-menu), still mounted, since a dialog opened from one
  // of its rows lives inside it. Once the dialog closes, the menu goes unless pointed at again.
  // (A modal dialog stops the pointer leaving the row from being heard.)
  useEffect(() => {
    if (!open) return;
    const watch = new MutationObserver(() => {
      if (!document.body.hasAttribute("data-scroll-locked")) later(false, CLOSE_MS);
    });
    watch.observe(document.body, { attributes: true, attributeFilter: ["data-scroll-locked"] });
    return () => watch.disconnect();
  });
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
        <div onMouseEnter={enter} onMouseMove={() => { if (!timer.current) enter(); }} onMouseLeave={leave} onContextMenu={() => { blockedUntil.current = Date.now() + BLOCK_MS; close(); }} onKeyDown={onKeyDown} data-menu-open={open || undefined}>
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
          data-hover-menu
          onOpenAutoFocus={(event) => event.preventDefault()}
          onMouseEnter={() => later(true, 0)}
          onMouseLeave={() => later(false, CLOSE_MS)}
          onKeyDown={(event) => { if (event.key === "ArrowLeft" && !(event.target instanceof HTMLInputElement)) close(); }}
          className="focus-ring z-float flex max-h-modal-height w-popover flex-col overflow-y-auto rounded-lg border border-line-subtle bg-surface-raised p-1 text-ink-primary shadow-overlay animate-pop-in data-[state=closed]:animate-pop-out"
        >
          {children(close)}
        </RadixPopover.Content>
      </RadixPopover.Portal>
    </RadixPopover.Root>
  );
}

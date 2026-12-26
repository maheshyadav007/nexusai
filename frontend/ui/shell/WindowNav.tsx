"use client";

import { useEffect, useRef, type MouseEvent } from "react";
import { LoomMark } from "@/ui/icons/LoomMark";
import { LoomName } from "@/ui/icons/LoomName";
import { IconButton } from "@/ui/primitives/IconButton";
import { Pressable } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";
import { BackForward } from "./BackForward";
import { useSidebarState } from "./sidebarState";

const BRAND = "flex h-control items-center gap-2 whitespace-nowrap rounded-md px-2 text-lg text-ink-primary";

/** The window bar's left end: the app's mark and name, alone. With the sidebar put away it opens
 *  it: pointing at it slides the sidebar in, and a click, a tap or Enter keeps it open. */
export function WindowNav() {
  const { pinned, peek, toggle, startPeek, cancelPeek, endPeek } = useSidebarState();
  const pressed = useRef(false);
  const press = (event: MouseEvent) => { pressed.current = event.detail === 0; toggle(); };
  // The name stops being a button once the sidebar is open, so the keyboard moves on to the one
  // that undoes it. A click leaves focus alone: moving it would bring up a tooltip nobody pointed at.
  useEffect(() => {
    if (!pressed.current) return;
    pressed.current = false;
    document.querySelector<HTMLElement>("[data-sidebar-toggle]")?.focus({ preventScroll: true });
  }, [pinned]);
  const brand = <><LoomMark /><LoomName label={t("app.brand")} /></>;
  return (
    <div className="window-nav -ml-4 flex shrink-0 items-center pl-2">
      {pinned ? <div className={BRAND}>{brand}</div> : (
        <Pressable aria-label={t("nav.brand.open")} aria-expanded={false} onClick={press} onPointerEnter={startPeek} onPointerLeave={peek ? endPeek : cancelPeek} className={`${BRAND} hover:bg-hover`}>{brand}</Pressable>
      )}
    </div>
  );
}

/** The sidebar's button, Back and Forward, at the left of the first row under the bar (2026-12-26).
 *  They stay put: open, that row is the sidebar's; put away, it's the page's header, whose name
 *  moves over for them. Slid in for a look, the sidebar covers them and brings its own (`peeking`). */
export function SidebarButtons({ peeking = false }: { peeking?: boolean }) {
  const { pinned, peek, toggle } = useSidebarState();
  const label = t(pinned ? "nav.collapse" : peeking ? "nav.pin" : "nav.expand");
  return (
    <div inert={!peeking && peek && !pinned} className={`flex h-header shrink-0 items-center gap-1 ${peeking ? "" : "sidebar-buttons border-b border-transparent"}`}>
      <IconButton icon="sidebar" {...(peeking ? {} : { "data-sidebar-toggle": true })} label={label} aria-expanded={pinned} onClick={toggle} />
      <BackForward />
    </div>
  );
}

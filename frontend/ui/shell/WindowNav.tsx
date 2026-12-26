"use client";

import { useEffect, useRef, type MouseEvent } from "react";
import { LoomMark } from "@/ui/icons/LoomMark";
import { LoomName } from "@/ui/icons/LoomName";
import { IconButton } from "@/ui/primitives/IconButton";
import { Pressable } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";
import { BackButton } from "./BackButton";
import { useSidebarState } from "./sidebarState";

const BRAND = "flex h-control items-center gap-2 whitespace-nowrap rounded-md text-lg text-ink-primary";

/** The window bar's left end (2026-12-26): the app's mark and name, the sidebar's button on the
 *  sidebar's own edge, and Back over the page it goes back from. Put away, the sidebar takes its
 *  button with it, and the button is there again while it's slid in for a look. The name then opens
 *  the sidebar: pointing at it slides it in, and a click, a tap or Enter keeps it open. */
export function WindowNav() {
  const { pinned, ready, peek, toggle, startPeek, cancelPeek, stayOpen, endPeek } = useSidebarState();
  const nav = useRef<HTMLDivElement>(null);
  // The button pressed goes away with the press, so the keyboard moves on to the one that
  // undoes it. A click leaves focus alone: moving it would bring up a tooltip nobody pointed at.
  const pressed = useRef(false);
  const press = (event: MouseEvent) => { pressed.current = event.detail === 0; toggle(); };
  useEffect(() => {
    if (!pressed.current) return;
    pressed.current = false;
    nav.current?.querySelector<HTMLElement>("[data-sidebar-toggle]")?.focus({ preventScroll: true });
  }, [pinned]);
  const brand = <><LoomMark /><LoomName label={t("app.brand")} /></>;
  return (
    <div ref={nav} className="window-nav relative -ml-4 flex shrink-0 items-center">
      <div data-ready={ready || undefined} className={`window-brand flex shrink-0 items-center pl-2 ${pinned ? "w-sidebar" : "w-brand"}`}>
        {pinned ? <div className={`${BRAND} px-2`}>{brand}</div> : (
          <Pressable data-sidebar-toggle aria-label={t("nav.expand")} aria-expanded={false} onClick={press} onPointerEnter={startPeek} onPointerLeave={peek ? endPeek : cancelPeek} className={`${BRAND} px-2 hover:bg-hover`}>{brand}</Pressable>
        )}
        {pinned || peek ? (
          <span data-pinned={pinned || undefined} className="window-sidebar-button" {...(pinned ? {} : { onPointerEnter: stayOpen, onPointerLeave: endPeek })}>
            <IconButton icon="sidebar" {...(pinned ? { "data-sidebar-toggle": true } : {})} label={t(pinned ? "nav.collapse" : "nav.pin")} aria-expanded={pinned} onClick={press} />
          </span>
        ) : null}
      </div>
      <span className="ml-2 flex"><BackButton /></span>
    </div>
  );
}

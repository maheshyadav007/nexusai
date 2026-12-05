"use client";

import { createContext, use, useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import appConfig from "@/app.config.json";

/** The sidebar is pinned open beside the page, or put away entirely (2026-12-05: no icon strip).
 *  Put away, pointing at the window's left edge slides it in over the page for a look (`peek`);
 *  the sidebar button pins it again from either state. */
interface SidebarState {
  pinned: boolean;
  /** False until the saved choice is applied, so a page doesn't open with the sidebar sliding. */
  ready: boolean;
  peek: boolean;
  setPeek: (peek: boolean) => void;
  /** Pinned: put it away. Put away or peeking: pin it open. */
  toggle: () => void;
  /** The pointer reached the left edge or the sidebar button: slide in after a short pause. */
  startPeek: () => void;
  /** It left before the pause was over: don't slide in. */
  cancelPeek: () => void;
  /** It's on the sidebar: stay. */
  stayOpen: () => void;
  /** It left the sidebar: slide away shortly, unless one of its menus is open. */
  endPeek: () => void;
}

// Put away, the sidebar slides in after the pointer rests on the left edge or its button this long,
// and slides away this long after it leaves (2026-12-05).
const PEEK_OPEN_MS = 150;
const PEEK_CLOSE_MS = 300;

const Context = createContext<SidebarState | null>(null);

export function SidebarProvider({ children }: { children: ReactNode }) {
  const [pinned, setPinned] = useState(true);
  const [peek, setPeek] = useState(false);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    try {
      setPinned(localStorage.getItem(appConfig.storageKeys.sidebar) !== "collapsed");
    } catch {
      // Storage can be blocked; the sidebar then starts open.
    }
    // Moves animate only from the next frame on, once the saved choice is in place.
    const frame = requestAnimationFrame(() => setReady(true));
    return () => cancelAnimationFrame(frame);
  }, []);
  const toggle = useCallback(() => {
    setPeek(false);
    setPinned((was) => {
      const next = !was;
      try {
        localStorage.setItem(appConfig.storageKeys.sidebar, next ? "open" : "collapsed");
      } catch {
        // Storage can be blocked; the choice then lasts until reload.
      }
      return next;
    });
  }, []);
  const opening = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const closing = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const startPeek = useCallback(() => {
    clearTimeout(closing.current);
    opening.current = setTimeout(() => setPeek(true), PEEK_OPEN_MS);
  }, []);
  const cancelPeek = useCallback(() => clearTimeout(opening.current), []);
  const stayOpen = useCallback(() => clearTimeout(closing.current), []);
  const endPeek = useCallback(() => {
    clearTimeout(opening.current);
    const close = () => {
      if (document.querySelector("[data-radix-popper-content-wrapper]")) closing.current = setTimeout(close, PEEK_CLOSE_MS);
      else setPeek(false);
    };
    closing.current = setTimeout(close, PEEK_CLOSE_MS);
  }, []);
  useEffect(() => () => { clearTimeout(opening.current); clearTimeout(closing.current); }, []);
  return <Context value={{ pinned, ready, peek, setPeek, toggle, startPeek, cancelPeek, stayOpen, endPeek }}>{children}</Context>;
}

export function useSidebarState(): SidebarState {
  const value = use(Context);
  if (!value) throw new Error("useSidebarState needs a SidebarProvider above it");
  return value;
}

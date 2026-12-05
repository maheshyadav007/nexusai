"use client";

import { createContext, use, useCallback, useEffect, useState, type ReactNode } from "react";
import appConfig from "@/app.config.json";

/** The sidebar is pinned open beside the page, or put away entirely (2026-12-05: no icon strip).
 *  Put away, pointing at the window's left edge slides it in over the page for a look (`peek`);
 *  the sidebar button pins it again from either state. */
interface SidebarState {
  pinned: boolean;
  peek: boolean;
  setPeek: (peek: boolean) => void;
  /** Pinned: put it away. Put away or peeking: pin it open. */
  toggle: () => void;
}

const Context = createContext<SidebarState | null>(null);

export function SidebarProvider({ children }: { children: ReactNode }) {
  const [pinned, setPinned] = useState(true);
  const [peek, setPeek] = useState(false);
  useEffect(() => {
    try {
      setPinned(localStorage.getItem(appConfig.storageKeys.sidebar) !== "collapsed");
    } catch {
      // Storage can be blocked; the sidebar then starts open.
    }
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
  return <Context value={{ pinned, peek, setPeek, toggle }}>{children}</Context>;
}

export function useSidebarState(): SidebarState {
  const value = use(Context);
  if (!value) throw new Error("useSidebarState needs a SidebarProvider above it");
  return value;
}

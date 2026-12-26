"use client";

import type { ReactNode } from "react";
import { useSidebarState } from "./sidebarState";

/** The columns under the window's bar. With the sidebar put away, the page's header makes room for
 *  the buttons at its left (`beside-sidebar-buttons`). */
export function ShellColumns({ children }: { children: ReactNode }) {
  const { pinned, ready } = useSidebarState();
  return <div data-sidebar={pinned ? "open" : "away"} data-ready={ready || undefined} className="shell-columns relative flex min-h-0 flex-1">{children}</div>;
}

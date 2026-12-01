"use client";

import { useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { desktopApi } from "@/ui/client/desktop";
import { t } from "@/ui/strings";
import { useJobs } from "@/ui/client/work";
import type { Job } from "@/ui/client/contracts.generated";
import { ActivityIsland } from "./ActivityIsland";
import { ApprovalQueue } from "./ApprovalQueue";
import { NotificationCenter } from "./NotificationCenter";

/** The desk's top edge: what's running in the middle, approvals and notices on the right. Search
 *  lives at the top of the sidebar. */
export function TopBar({ jobs, waiting }: { jobs?: readonly Job[]; waiting?: ReactNode }) {
  const live = useJobs();
  const shown = jobs ?? live.data?.jobs ?? [];
  const [caption, setCaption] = useState<HTMLElement | null>(null);
  useEffect(() => {
    if (desktopApi()?.platform !== "win32") return;
    let timer: ReturnType<typeof setTimeout>;
    const find = () => { const target = document.getElementById("nexus-window-tools"); if (target) setCaption(target); else timer = setTimeout(find, 50); };
    find(); return () => clearTimeout(timer);
  }, []);
  const content = <>
      <span aria-hidden />
      <div className="flex min-w-0 justify-center"><ActivityIsland jobs={shown} /></div>
      <div className="flex items-center justify-end gap-1">{waiting ?? <ApprovalQueue />}<NotificationCenter /></div>
  </>;
  if (caption) return createPortal(content, caption);
  return (
    <header className="press-text grid h-topbar shrink-0 grid-cols-topbar items-center gap-4 px-5">
      {content}
    </header>
  );
}

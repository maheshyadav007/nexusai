"use client";

import { useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { desktopApi } from "@/ui/client/desktop";
import { t } from "@/ui/strings";
import { useJobs } from "@/ui/client/work";
import { ActivityIsland, type Activity } from "./ActivityIsland";
import { ApprovalQueue } from "./ApprovalQueue";
import { NotificationCenter } from "./NotificationCenter";

const STAGES = 4;

/** The desk's top edge: what's running in the middle, approvals and notices on the right. Search
 *  lives at the top of the sidebar. */
export function TopBar({ activities, waiting }: { activities?: readonly Activity[]; waiting?: ReactNode }) {
  const jobs = useJobs();
  const live = (jobs.data?.jobs ?? []).map((job) => ({ id: job.id, title: job.title, detail: job.status, completed: job.progress != null && job.total ? Math.floor((job.progress / job.total) * STAGES) : 1 }));
  const shown = activities ?? live;
  const [caption, setCaption] = useState<HTMLElement | null>(null);
  useEffect(() => {
    if (desktopApi()?.platform !== "win32") return;
    let timer: ReturnType<typeof setTimeout>;
    const find = () => { const target = document.getElementById("nexus-window-tools"); if (target) setCaption(target); else timer = setTimeout(find, 50); };
    find(); return () => clearTimeout(timer);
  }, []);
  const content = <>
      <span aria-hidden />
      <div className="flex min-w-0 justify-center"><ActivityIsland activities={shown} /></div>
      <div className="flex items-center justify-end gap-1">{waiting ?? <ApprovalQueue />}<NotificationCenter /></div>
  </>;
  if (caption) return createPortal(content, caption);
  return (
    <header className="press-text grid h-topbar shrink-0 grid-cols-3 items-center gap-4 px-5">
      {content}
    </header>
  );
}

"use client";

import { useRouter } from "next/navigation";
import { useLeadName } from "@/ui/client/home";
import { useMessageSummary } from "@/ui/client/messages";
import { Pressable } from "@/ui/primitives/Pressable";
import { Tooltip } from "@/ui/primitives/Tooltip";
import { useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { desktopApi } from "@/ui/client/desktop";
import { t } from "@/ui/strings";
import { useJobs } from "@/ui/client/work";
import type { Job } from "@/ui/client/contracts.generated";
import { ActivityIsland } from "./ActivityIsland";
import { ApprovalQueue } from "./ApprovalQueue";
import { NotificationCenter } from "./NotificationCenter";
import { Icon } from "@/ui/icons";
import { TOP_ITEM } from "@/ui/primitives/topItem";
import { IconButton } from "@/ui/primitives/IconButton";
import { useSidebarState } from "./sidebarState";
import { BackButton } from "./BackButton";

/** The window's one bar: the sidebar's button and Back at the left, what's running in the middle,
 *  problems, mentions, approvals and notices at the right, all of one size. Search lives at the top
 *  of the sidebar. */
export function TopBar({ jobs, waiting, notifications, problems }: { problems?: ReactNode; jobs?: readonly Job[]; waiting?: ReactNode; notifications?: ReactNode }) {
  const live = useJobs();
  const router = useRouter();
  const mentions = useMessageSummary().data;
  const agent = useLeadName();
  const sidebar = useSidebarState();
  const shown = jobs ?? live.data?.jobs ?? [];
  const [caption, setCaption] = useState<HTMLElement | null>(null);
  useEffect(() => {
    if (desktopApi()?.platform !== "win32") return;
    let timer: ReturnType<typeof setTimeout>;
    const find = () => { const target = document.getElementById("nexus-window-tools"); if (target) setCaption(target); else timer = setTimeout(find, 50); };
    find(); return () => clearTimeout(timer);
  }, []);
  const content = <>
      {/* The sidebar's button and Back, always in the same place, whether the sidebar is open or put
          away (2026-12-25). Put away, pointing at the button slides the sidebar in for a look. */}
      <div className="window-nav -ml-2 flex items-center gap-1">
        <IconButton icon="sidebar" label={t(sidebar.pinned ? "nav.collapse" : sidebar.peek ? "nav.pin" : "nav.expand")} aria-expanded={sidebar.pinned} onClick={sidebar.toggle} {...(sidebar.pinned ? {} : { onPointerEnter: sidebar.startPeek, onPointerLeave: sidebar.endPeek })} />
        <BackButton />
      </div>
      {/* Centred on the window, whatever sits left of the bar (the sidebar, the app's name). A
          full-width row centres it on whole pixels; moving it back by half its own width put its
          text on a half pixel whenever that width was odd, and the text went soft (2026-12-03).
          On a narrow window it takes the bar's middle and shrinks, so it never covers Back. */}
      <div className="island-anchor pointer-events-none z-float flex min-w-0 items-center justify-center lg:fixed lg:inset-x-0 lg:top-0"><div className="pointer-events-auto min-w-0 max-w-full"><ActivityIsland jobs={shown} /></div></div>
      <div className="col-start-3 -mr-2 flex items-center justify-end gap-1">
        {problems}
        <Tooltip content={t("messages.mention.breakdown", { agent, you: mentions?.mentions_me ?? 0, posty: mentions?.mentions_posty ?? 0 })}><Pressable aria-label={t("messages.mention.total", { count: mentions?.mentions ?? 0 })} onClick={() => router.push("/messages?mentions=1")} className={`${TOP_ITEM} ${mentions?.mentions ? "text-chat-mentionInk" : ""}`}><Icon name="mention" />{mentions?.mentions ? <span className="text-sm tabular-nums">{mentions.mentions}</span> : null}</Pressable></Tooltip>{waiting ?? <ApprovalQueue />}{notifications ?? <NotificationCenter />}</div>
  </>;
  if (caption) return createPortal(content, caption);
  return (
    <header className="press-text grid h-topbar shrink-0 grid-cols-3 items-center gap-4 border-b border-line-subtle px-4">
      {content}
    </header>
  );
}

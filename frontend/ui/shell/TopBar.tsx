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
import { WindowNav } from "./WindowNav";

/** The window's one bar: the app's name at the left, what's running in the middle, problems,
 *  mentions, approvals and notices at the right, all of one size. The sidebar's button, Back,
 *  Forward and search are in the row under it. */
export function TopBar({ jobs, waiting, notifications, problems }: { problems?: ReactNode; jobs?: readonly Job[]; waiting?: ReactNode; notifications?: ReactNode }) {
  const live = useJobs();
  const router = useRouter();
  const mentions = useMessageSummary().data;
  const agent = useLeadName();
  const shown = jobs ?? live.data?.jobs ?? [];
  const [caption, setCaption] = useState<HTMLElement | null>(null);
  useEffect(() => {
    if (desktopApi()?.platform !== "win32") return;
    let timer: ReturnType<typeof setTimeout>;
    const find = () => { const target = document.getElementById("nexus-window-tools"); if (target) setCaption(target); else timer = setTimeout(find, 50); };
    find(); return () => clearTimeout(timer);
  }, []);
  const content = <>
      <WindowNav />
      {/* Centred on the window, whatever sits at its left. A
          full-width row centres it on whole pixels; moving it back by half its own width put its
          text on a half pixel whenever that width was odd, and the text went soft (2026-12-03).
          On a narrow window it takes the bar's middle and shrinks, so it never covers the name. */}
      <div className="island-anchor pointer-events-none z-float flex min-w-0 flex-1 items-center justify-center lg:fixed lg:inset-x-0 lg:top-0"><div className="pointer-events-auto min-w-0 max-w-full"><ActivityIsland jobs={shown} /></div></div>
      <div className="-mr-2 ml-auto flex shrink-0 items-center justify-end gap-1">
        {problems}
        <Tooltip content={t("messages.mention.breakdown", { agent, you: mentions?.mentions_me ?? 0, posty: mentions?.mentions_posty ?? 0 })}><Pressable aria-label={t("messages.mention.total", { count: mentions?.mentions ?? 0 })} onClick={() => router.push("/messages?mentions=1")} className={`${TOP_ITEM} ${mentions?.mentions ? "text-chat-mentionInk" : ""}`}><Icon name="mention" />{mentions?.mentions ? <span className="text-sm tabular-nums">{mentions.mentions}</span> : null}</Pressable></Tooltip>{waiting ?? <ApprovalQueue />}{notifications ?? <NotificationCenter />}</div>
  </>;
  if (caption) return createPortal(content, caption);
  return (
    <header className="press-text flex h-topbar shrink-0 items-center gap-4 border-b border-line-subtle px-4">
      {content}
    </header>
  );
}

"use client";

import { useId, useState, type ReactNode } from "react";
import { Icon } from "@/ui/icons";
import { Pressable } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";

/** Answers open in full. The person may fold settled replies; decisions stay visible. */
export function RoomPostyReply({ turn, agent, preview, mustShow, children }: { turn?: number | undefined; agent: string; preview: string; mustShow: boolean; children: ReactNode }) {
  const [expanded, setExpanded] = useState(true);
  const id = useId();
  const open = mustShow || expanded;
  return (
    <section data-testid="room-posty-reply" data-turn={turn} className="rounded-lg border border-line-subtle bg-surface-raised">
      <div className="flex items-center gap-2 px-3 pt-3 text-sm text-ink-muted">
        <Icon name="agent" className="h-4 w-4" />
        <span className="font-medium text-ink-primary">{agent}</span>
        <span className="min-w-0 flex-1 truncate">{t("rooms.agentOnly")}</span>
        {!mustShow ? <Pressable aria-expanded={open} aria-controls={id} onClick={() => setExpanded(!expanded)} className="flex shrink-0 items-center gap-1 rounded-sm px-1 py-1 text-ink-secondary hover:bg-hover">
          {t(open ? "rooms.reply.hide" : "rooms.reply.show")}
          <Icon name={open ? "chevronDown" : "chevronRight"} className="h-3 w-3" />
        </Pressable> : null}
      </div>
      {!open ? <div className="px-3 pb-3 pt-2"><p className="line-clamp-2 break-words text-md text-ink-secondary">{preview.replace(/\s+/g, " ").trim() || t("rooms.reply.noText")}</p></div> : null}
      <div id={id} hidden={!open} className="p-3">{children}</div>
    </section>
  );
}

"use client";

import type { ReactNode } from "react";
import { useWhen } from "@/ui/client/format";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Pressable } from "@/ui/primitives/Pressable";

// What set the work below it going, when nobody typed it here and no session sent it: a wake-up, new
// mail, a task's start. What a session sent is a SessionMessage. One box on the left for all of them, with what and when on top and what it's about
// under it. Only what the person typed is on the right (Mahesh, 2026-12-27).

const TRIGGER_BOX = "max-w-full rounded-sm bg-selected text-left";

interface WordsProps { mark: ReactNode; cause: string; time?: string | null | undefined; now?: ReactNode; asks?: boolean; pressable?: boolean; children: ReactNode }

/** The two lines of the box. `now` stands where the time would, for one that has more to say. */
function TriggerWords({ mark, cause, time, now, asks = false, pressable = false, children }: WordsProps) {
  const when = useWhen();
  const at = now ?? (time ? <time dateTime={time}>{when(time)}</time> : null);
  return (
    <span className={`flex flex-col gap-1 rounded-sm px-3 py-2 ${pressable ? "transition-colors duration-fast hover:bg-hover" : ""}`}>
      <span data-testid="trigger-cause" className={`flex items-center gap-2 text-sm tabular-nums ${asks ? "text-agent-waiting" : "text-ink-secondary"}`}>
        {mark}
        <span>{cause}{at ? <> · {at}</> : null}</span>
      </span>
      <span className="whitespace-pre-wrap break-words text-md text-ink-primary">{children}</span>
    </span>
  );
}

export function Trigger({ items = [], open, onPress, ...words }: Omit<WordsProps, "pressable"> & { items?: readonly MenuItem[]; open?: boolean; onPress?: (() => void) | undefined }) {
  return (
    <ContextMenu items={[...items]}>
      <div data-testid="trigger" className="mt-2 flex">
        {onPress ? <Pressable {...(open === undefined ? {} : { "aria-expanded": open })} onClick={onPress} className={TRIGGER_BOX}><TriggerWords {...words} pressable /></Pressable> : <div className={TRIGGER_BOX}><TriggerWords {...words} /></div>}
      </div>
    </ContextMenu>
  );
}

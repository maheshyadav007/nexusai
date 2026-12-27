"use client";

import type { ReactNode } from "react";
import { plainText } from "@/ui/client/plainText";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Pressable } from "@/ui/primitives/Pressable";

// What one session sends another. The box is the message; the other session's name stands outside it
// on a soft arc: at the bottom left when it goes out, at the top left when it comes in, so the side
// says which way it went. One line of it is enough here, because a press opens the session where it
// stands whole. What the chat's own agent writes is never in a box: sent on, it has only the arc
// under it. What starts work with no session on the other side, such as a wake-up, is a Trigger
// instead (Mahesh, 2026-12-27).

/** One short curve: down from what was sent to the session it went to, or up from what came back to
 *  the session it came from. */
export function Curve({ up = false }: { up?: boolean }) {
  return (
    <svg aria-hidden viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" className={`h-4 w-4 shrink-0 text-ink-faint ${up ? "translate-y-1" : "-translate-y-1"}`}>
      <path d={up ? "M1 14C1 7 6 2.5 15 2.5" : "M1 2C1 9 6 13.5 15 13.5"} />
    </svg>
  );
}

/** A message on one line, without its marks. */
export const oneLine = (text: string) =>
  plainText(text).replace(/^\s*(?:#+|[-*>]|\d+\.)\s+/gm, "").replace(/\*\*|__|`/g, "").replace(/\s+/g, " ").trim();

interface Props {
  way: "in" | "out";
  /** The other session's title. */
  name: string;
  /** Beside it: whose it is, where it stands, or when. */
  side?: ReactNode;
  strong?: boolean;
  /** The message as it is, cut to one line. */
  text?: string;
  /** The whole message, where nothing else in this chat says it. */
  children?: ReactNode;
  items?: MenuItem[];
  onOpen?: (() => void) | undefined;
}

export function SessionMessage({ way, name, side, strong = false, text = "", children, items = [], onOpen }: Props) {
  const line = oneLine(text);
  // Work that's no more than its title has nothing to add to it.
  const peek = !children && line && line !== name.trim() ? line : "";
  const hover = onOpen ? "transition-colors duration-fast group-hover/message:bg-hover" : "";
  const label = (
    <span data-testid="message-session" className="flex min-w-0 max-w-full items-center gap-2 pl-2 text-left">
      <Curve up={way === "in"} />
      <span className={`min-w-0 truncate text-md ${strong ? "text-ink-primary" : "text-ink-secondary"}`} title={name}>{name}</span>
      {side}
    </span>
  );
  const whole = children ? <div className="max-w-full self-start rounded-md bg-selected px-3 py-2">{children}</div> : null;
  const box = peek ? <span data-testid="message-line" className="max-w-full self-start rounded-md bg-selected"><span className={`block truncate rounded-md px-3 py-2 text-left text-md text-ink-primary ${hover}`}>{peek}</span></span> : null;
  const press = "focus-ring group/message flex min-w-0 max-w-full flex-col gap-1 self-start rounded-md";
  const body = way === "in" ? <>{label}{box}</> : <>{box}{label}</>;
  // With no box, the name's own row lights up.
  const row = box ? "" : "py-1 pr-2 transition-colors duration-fast hover:bg-hover";
  const head = onOpen ? <Pressable onClick={onOpen} className={`${press} ${row}`}>{body}</Pressable> : <div className={`flex min-w-0 max-w-full flex-col gap-1 ${box ? "" : "py-1"}`}>{body}</div>;
  return (
    <ContextMenu items={items}>
      <div data-testid="session-message" data-way={way} className="my-1 flex min-w-0 flex-col">{way === "in" ? <>{head}{whole}</> : <>{whole}{head}</>}</div>
    </ContextMenu>
  );
}

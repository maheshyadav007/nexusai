"use client";

import type { HTMLAttributes, ReactNode, Ref } from "react";
import { Pressable } from "./Pressable";

/** A titled group of rows. Every page's lists use it, so a list reads the same everywhere: a small
 * heading with its count, then rows on the page with a hairline between them. */
export function ListGroup({ title, detail, tone = "default", label, children }: { title: string; detail?: string | undefined; tone?: "default" | "waiting" | "danger"; label?: string; children: ReactNode }) {
  const color = tone === "waiting" ? "text-agent-waiting" : tone === "danger" ? "text-status-danger" : "text-ink-primary";
  return (
    <section aria-label={label ?? title} className="flex flex-col gap-1">
      <h2 className={`mx-3 flex items-baseline gap-2 text-sm font-medium ${color}`}>
        {title}
        {detail ? <span className="font-normal text-ink-muted">{detail}</span> : null}
      </h2>
      {/* No panel: rows on the page, a hairline between them (2026-12 look). */}
      <ul className="flex flex-col">{children}</ul>
    </section>
  );
}

const LEAD = {
  // A dot, a tick box or a small tile.
  icon: "w-6",
  // A time such as 10:30 PM.
  time: "w-guide",
  // A day and a time, such as Fri 9:00 AM.
  day: "w-day",
} as const;

/** One row: what leads it (a tick box, a time, an avatar), its title, one small grey line about
 * it, and what can be done with it. Pass onOpen and the body becomes the button that opens it. */
/** What a wrapper such as ContextMenu passes on (its handlers and ref) reaches the row itself.
 *  `below`: what opens under the row, on the same surface.
 *  `plain`: a short row with no hairline above it, for one-line lists such as Sessions (2026-12-06). */
export function ListRow({ lead, leadWidth = "icon", title, meta, trailing, actions, onOpen, testid, state, plain = false, below, className = "", ref, onClick, ...rest }: { lead?: ReactNode; leadWidth?: keyof typeof LEAD; title: ReactNode; meta?: ReactNode; trailing?: ReactNode; actions?: ReactNode; onOpen?: () => void; testid?: string; state?: string; plain?: boolean; below?: ReactNode; ref?: Ref<HTMLLIElement> } & Omit<HTMLAttributes<HTMLLIElement>, "title">) {
  const pad = plain ? "py-2" : "py-3";
  const body = (
    <span className="flex min-w-0 flex-1 flex-col gap-1">
      <span className="min-w-0 truncate text-md text-ink-primary">{title}</span>
      {meta ? <span className="min-w-0 truncate text-sm text-ink-muted">{meta}</span> : null}
    </span>
  );
  return (
    <li
      ref={ref}
      {...rest}
      // The whole row opens it, not only its title: a click in the gap or on the date used to do nothing.
      onClick={(event) => {
        onClick?.(event);
        if (onOpen && !(event.target as Element).closest("button, a, input, [role=menuitem]")) onOpen();
      }}
      data-testid={testid}
      {...(state === undefined ? {} : { "data-state": state })}
      className={`${className} ${onOpen ? "cursor-pointer" : ""} group flex ${below === undefined ? "" : "flex-wrap"} items-center gap-3 px-3 data-[state=open]:rounded-lg data-[state=open]:bg-surface-raised data-[state=open]:shadow-raised hover:rounded-lg focus-within:rounded-lg transition-colors duration-fast hover:bg-surface-raised hover:shadow-raised focus-within:bg-surface-raised ${plain ? "rounded-lg" : "border-t border-line-subtle first:border-t-0 hover:border-transparent"}`}>
      {lead !== undefined ? <span className={`flex shrink-0 items-center justify-center ${LEAD[leadWidth]}`}>{lead}</span> : null}
      {onOpen ? (
        <Pressable onClick={onOpen} className={`focus-ring flex min-w-0 flex-1 rounded-md ${pad} text-left`}>{body}</Pressable>
      ) : (
        <div className={`flex min-w-0 flex-1 ${pad}`}>{body}</div>
      )}
      {/* What's always shown (a date, a count, a switch), and what shows while the row is pointed at. */}
      {trailing ? <span className={`flex shrink-0 items-center gap-1 ${actions ? "group-hover:hidden group-focus-within:hidden" : ""}`}>{trailing}</span> : null}
      {actions ? <span className="hidden shrink-0 items-center gap-1 group-hover:flex group-focus-within:flex">{actions}</span> : null}
      {below === undefined ? null : <div className="-mt-3 w-full">{below}</div>}
    </li>
  );
}

/** A small dot between bits of a meta line. */
export function MetaDot() {
  return <span aria-hidden className="h-1 w-1 shrink-0 rounded-full bg-line-strong" />;
}

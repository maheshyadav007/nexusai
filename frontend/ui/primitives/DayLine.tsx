"use client";

import type { HTMLAttributes, ReactNode, Ref } from "react";
import { Pressable } from "./Pressable";
import { usePlace } from "./Track";

/** Where a row falls in its day: at a time (0 is the first midnight, 1 the next), or all day long. */
export type DayPlace = { at: number; words: string; tone: DayTone } | { all: string; tone?: "paused" };
export type DayTone = "past" | "problem" | "next" | "ahead" | "paused";

const SQUARES: Record<DayTone, string> = {
  past: "bg-line-strong",
  problem: "border-2 border-status-warning bg-surface-page",
  next: "bg-time-now",
  ahead: "bg-ink-primary",
  paused: "border border-ink-faint bg-surface-page",
};
const WORDS: Record<DayTone, string> = {
  past: "text-ink-muted",
  problem: "font-medium text-status-warning",
  next: "font-medium text-time-now",
  ahead: "text-ink-secondary",
  paused: "text-ink-muted",
};
// Past this part of the day a time is written before its square, so it never runs off the end.
const LATE = 0.62;

function At({ at, className, children }: { at: number; className: string; children?: ReactNode }) {
  const ref = usePlace<HTMLSpanElement>({ at });
  return <span ref={ref} className={`absolute ${className}`}>{children}</span>;
}

/** A page of rows sharing one day, midnight to midnight, with now drawn down through all of them
 *  (2026-12-25). Each row says its time in words too, so the line itself is only for the eye. */
export function DayLine({ now, nowLabel, hours, children }: { now: number; nowLabel: string; hours: readonly { at: number; label: string }[]; children: ReactNode }) {
  return (
    <div data-testid="day-line-page" className="relative isolate">
      <div aria-hidden className="pointer-events-none absolute inset-0 grid grid-cols-dayline gap-4 px-3">
        <span className="nx-dayline-track relative col-start-2">
          <At at={now} className="nx-day-now inset-y-0 w-px bg-time-now opacity-60" />
        </span>
      </div>
      <div aria-hidden className="relative grid h-row grid-cols-dayline gap-4 px-3 text-sm tabular-nums text-ink-muted">
        <span className="relative col-start-2">
          {hours.filter((hour) => Math.abs(hour.at - now) > 0.13).map((hour) => <At key={hour.at} at={hour.at} className="nx-day-word">{hour.label}</At>)}
          <At at={now} className="nx-day-word bg-surface-page px-1 font-medium text-time-now">{nowLabel}</At>
        </span>
      </div>
      <div className="flex flex-col gap-5">{children}</div>
    </div>
  );
}

function Place({ place }: { place: DayPlace }) {
  // Words sit on the line, over the page's own colour, and over the row's while it's pointed at.
  const words = "bg-surface-page whitespace-nowrap px-1 text-sm tabular-nums group-hover:bg-surface-raised";
  if ("all" in place) {
    return (
      <span className="relative flex h-full items-center justify-center">
        <span aria-hidden className={`absolute inset-x-0 h-px ${place.tone === "paused" ? "bg-line-subtle" : "bg-ink-faint"}`} />
        <span className={`relative max-w-full truncate ${words} ${place.tone === "paused" ? "text-ink-muted" : "text-ink-secondary"}`}>{place.all}</span>
      </span>
    );
  }
  const late = place.at > LATE;
  return (
    <span className="relative flex h-full items-center">
      <span aria-hidden className="absolute inset-x-0 h-px bg-line-subtle" />
      <At at={place.at} className={`flex items-center gap-1 ${late ? "nx-day-late flex-row-reverse" : "nx-day-early"}`}>
        <span aria-hidden className={`h-3 w-3 shrink-0 rounded-xs ${SQUARES[place.tone]}`} />
        <span className={`${words} ${WORDS[place.tone]}`}>{place.words}</span>
      </At>
    </span>
  );
}

/** One row of a DayLine: its name, where it falls in the day, and how it went last. `control` (a
 *  switch) takes the last one's place while the row is pointed at. `note` is a line of its own
 *  under them, for what needs the person. */
export function DayLineRow({ name, title, done = false, quiet = false, place, end, control, note, mark, onOpen, testid, state, ref, onClick, ...rest }: { name: string; title?: string | undefined; done?: boolean; quiet?: boolean; place: DayPlace; end?: ReactNode; control?: ReactNode; note?: ReactNode; mark?: ReactNode; onOpen?: (() => void) | undefined; testid: string; state?: string; ref?: Ref<HTMLLIElement> } & Omit<HTMLAttributes<HTMLLIElement>, "title">) {
  const words = <span className={`min-w-0 truncate text-md ${done ? "text-ink-muted line-through" : quiet ? "text-ink-muted" : "text-ink-primary"}`}>{name}</span>;
  return (
    <li
      ref={ref}
      {...rest}
      data-testid={testid}
      data-row={state}
      title={title}
      onClick={(event) => {
        onClick?.(event);
        if (onOpen && !(event.target as Element).closest("button, a, input, [role=menuitem]")) onOpen();
      }}
      className={`group relative rounded-lg px-3 py-1 transition-colors duration-fast hover:bg-surface-raised hover:shadow-raised data-[state=open]:bg-surface-raised ${onOpen ? "cursor-pointer" : ""}`}
    >
      <div className="grid h-control grid-cols-dayline-in items-center gap-4">
        <span className="flex min-w-0 items-center gap-2">
          {onOpen ? <Pressable onClick={onOpen} className="flex min-w-0 rounded-sm text-left">{words}</Pressable> : words}
          {mark}
        </span>
        <Place place={place} />
        <span className="flex min-w-0 items-center justify-end text-md">
          <span className={`min-w-0 truncate text-sm ${control ? "group-focus-within:hidden group-hover:hidden" : ""}`}>{end}</span>
          {/* Kept where the keyboard reaches it: only its look waits for the pointer. */}
          {control ? <span className="sr-only group-focus-within:not-sr-only group-hover:not-sr-only">{control}</span> : null}
        </span>
      </div>
      {note ? <p className="pb-1 text-md text-ink-muted">{note}</p> : null}
    </li>
  );
}

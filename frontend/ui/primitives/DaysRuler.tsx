"use client";

import { useState, type DragEvent } from "react";
import { Tooltip } from "./Tooltip";

export type RulerTone = "past" | "problem" | "next" | "ahead" | "new" | "suggested";

export interface RulerMark {
  id: string;
  tone: RulerTone;
  label: string;
  onOpen?: (() => void) | undefined;
}

const TONES: Record<RulerTone, string> = {
  past: "bg-line-strong opacity-60",
  problem: "border border-status-warning",
  next: "bg-time-now",
  ahead: "bg-ink-primary",
  // Being added: where it will go.
  new: "border border-time-now",
  suggested: "border border-dashed border-ink-muted",
};

/** One square, with its name on hover. The list under a ruler says the same, so it isn't a Tab stop. */
function RulerSquare({ mark }: { mark: RulerMark }) {
  return (
    <Tooltip content={mark.label} side="top">
      <button type="button" tabIndex={-1} aria-label={mark.label} data-tone={mark.tone} onClick={mark.onOpen} className={`block h-2 w-2 rounded-xs ${TONES[mark.tone]}`} />
    </Tooltip>
  );
}

export interface RulerDay {
  id: string;
  name: string;
  /** The day with its date, on hover. */
  date: string;
  /** Its full name and what's on it, for a screen reader. */
  label: string;
  /** What's still open first: it's what the few squares show. */
  marks: readonly RulerMark[];
  today?: boolean;
  past?: boolean;
}

// Three small squares fit under a day; more is a count.
const MOST_ON_A_DAY = 3;
const WEEK = 7;

/** Two weeks as a line of day names, small squares only under a day that has something, so an empty
 *  fortnight is just its days (2026-12-25). A narrow window has the first week only. What's
 *  `carried` can be dropped on a day. */
export function DaysRuler({ label, days, carried, onDrop }: { label: string; days: readonly RulerDay[]; carried: (event: DragEvent) => boolean; onDrop: (event: DragEvent, day: string) => void }) {
  const [over, setOver] = useState<string | null>(null);
  return (
    <ul aria-label={label} data-testid="days-ruler" className="flex">
      {days.map((day, index) => {
        const rest = day.marks.length > MOST_ON_A_DAY ? day.marks.length - MOST_ON_A_DAY + 1 : 0;
        return (
          <li
            key={day.id}
            aria-label={day.label}
            data-day={day.id}
            data-over={over === day.id || undefined}
            onDragOver={(event) => { if (!carried(event)) return; event.preventDefault(); setOver(day.id); }}
            onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(null); }}
            onDrop={(event) => { if (!carried(event)) return; event.preventDefault(); setOver(null); onDrop(event, day.id); }}
            className={`min-w-0 flex-1 flex-col items-center gap-1 rounded-md py-1 transition-colors duration-fast ${index >= WEEK ? "hidden md:flex" : "flex"} ${over === day.id ? "bg-selected" : ""}`}
          >
            <Tooltip content={day.date}>
              <span aria-hidden className={`max-w-full truncate text-sm ${day.today ? "font-medium text-time-now" : day.past ? "text-ink-faint" : "text-ink-secondary"}`}>{day.name}</span>
            </Tooltip>
            {day.marks.length ? (
              <span className="flex h-3 items-center gap-1">
                {day.marks.slice(0, rest ? MOST_ON_A_DAY - 1 : undefined).map((mark) => <RulerSquare key={mark.id} mark={mark} />)}
                {rest ? <span className="text-xs tabular-nums text-ink-muted">+{rest}</span> : null}
              </span>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

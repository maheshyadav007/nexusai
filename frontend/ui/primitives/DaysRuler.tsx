"use client";

import { useState, type DragEvent } from "react";
import { RulerSquare, type RulerMark } from "./DayRuler";
import { Tooltip } from "./Tooltip";

export interface RulerDay {
  id: string;
  name: string;
  /** The day with its date, on hover. */
  date: string;
  /** Its full name and what's on it, for a screen reader. */
  label: string;
  marks: readonly RulerMark[];
  today?: boolean;
  weekend?: boolean;
  /** The first of its week, with a longer line. */
  first?: boolean;
}

// Five squares fit; the rest of a taller day is a count, so a busy one never grows the ruler.
const MOST_ON_A_DAY = 5;
const WEEK = 7;

/** Two weeks, a square for each thing on a day. A narrow window has the first week only. What's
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
            className={`min-w-0 flex-1 flex-col rounded-md transition-colors duration-fast ${index >= WEEK ? "hidden md:flex" : "flex"} ${over === day.id ? "bg-selected" : ""}`}
          >
            <span className="flex h-ruler flex-col-reverse items-center gap-1 pb-1">
              {day.marks.slice(0, rest ? MOST_ON_A_DAY - 1 : undefined).map((mark) => <RulerSquare key={mark.id} mark={mark} />)}
              {rest ? <span className="text-xs tabular-nums text-ink-muted">+{rest}</span> : null}
            </span>
            <span aria-hidden className={`border-l ${day.first ? "h-3" : "mb-1 h-2"} ${day.today ? "border-t-2 border-l-line-strong border-t-time-now" : "border-line-strong"}`} />
            <Tooltip content={day.date}>
              <span aria-hidden className={`mt-1 truncate text-center text-sm tabular-nums ${day.today ? "font-medium text-time-now" : day.weekend ? "text-ink-faint" : "text-ink-muted"}`}>{day.name}</span>
            </Tooltip>
          </li>
        );
      })}
    </ul>
  );
}

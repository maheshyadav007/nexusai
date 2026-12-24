"use client";

import type { ReactNode } from "react";
import { Tooltip } from "./Tooltip";
import { usePlace } from "./Track";

export type RulerTone = "past" | "problem" | "next" | "ahead" | "new";

export interface RulerMark {
  id: string;
  tone: RulerTone;
  label: string;
  onOpen?: (() => void) | undefined;
}

/** Marks too close to stand side by side, one on the other. `at` is 0 at the first midnight, 1 at the next. */
export interface RulerColumn {
  at: number;
  marks: readonly RulerMark[];
}

const TONES: Record<RulerTone, string> = {
  past: "bg-line-strong opacity-60",
  problem: "border-2 border-status-warning",
  next: "bg-time-now",
  ahead: "bg-ink-primary",
  // Being added: where it will go.
  new: "border-2 border-time-now",
};

// The rest of a tall column is a count, so a busy hour never grows the ruler.
// Four stay clear of the word for now above them.
const MOST_IN_A_COLUMN = 4;
const QUARTERS = Array.from({ length: 97 }, (_, index) => index);
// Heights in the drawing's own units, 16 to the ruler's tick row.
const tick = (index: number) => (index % 24 === 0 ? 16 : index % 4 === 0 ? 10 : 6);
const ticks = (from: number, to: number) => QUARTERS.filter((index) => index / 96 >= from && index / 96 < to).map((index) => `M${index} 0V${tick(index)}`).join("");

function Place({ at, className, children }: { at: number; className: string; children: ReactNode }) {
  const ref = usePlace<HTMLSpanElement>({ at });
  return <span ref={ref} className={`nx-ruler-at ${className}`}>{children}</span>;
}

/** One square, with its name on hover. The list under a ruler says the same, so it isn't a Tab stop. */
export function RulerSquare({ mark }: { mark: RulerMark }) {
  return (
    <Tooltip content={mark.label} side="top">
      <button type="button" tabIndex={-1} aria-label={mark.label} data-tone={mark.tone} onClick={mark.onOpen} className={`block h-3 w-3 rounded-xs ${TONES[mark.tone]}`} />
    </Tooltip>
  );
}

/** A day from midnight to midnight: what ran, now, and what's to come. The list under it says the
 *  same in words, so its marks aren't stops for the Tab key. */
export function DayRuler({ label, now, nowLabel, next, columns, hours }: { label: string; now: number; nowLabel: string; next: number | null; columns: readonly RulerColumn[]; hours: readonly string[] }) {
  return (
    <div role="group" aria-label={label} data-testid="day-ruler" className="flex flex-col px-3">
      <div className="relative h-ruler">
        {columns.map((column) => {
          const over = column.marks.length > MOST_IN_A_COLUMN ? column.marks.length - MOST_IN_A_COLUMN + 1 : 0;
          return (
            <Place key={`${column.at}-${column.marks[0]?.id}`} at={column.at} className="bottom-1 flex flex-col-reverse items-center gap-1">
              {column.marks.slice(0, over ? MOST_IN_A_COLUMN - 1 : undefined).map((mark) => <RulerSquare key={mark.id} mark={mark} />)}
              {over ? <span className="text-xs tabular-nums text-ink-muted">+{over}</span> : null}
            </Place>
          );
        })}
        <Place at={now} className="inset-y-0 flex flex-col items-center">
          <span className="text-sm font-medium text-time-now">{nowLabel}</span>
          <span aria-hidden className="w-px flex-1 bg-time-now" />
        </Place>
      </div>
      <svg aria-hidden viewBox="0 0 96 16" preserveAspectRatio="none" className="h-4 w-full overflow-visible">
        <path d={ticks(0, now)} vectorEffect="non-scaling-stroke" className="stroke-line-subtle" />
        <path d={ticks(now, 2)} vectorEffect="non-scaling-stroke" className="stroke-ink-faint" />
        {next === null ? null : <path d={`M${now * 96} 0H${next * 96}`} vectorEffect="non-scaling-stroke" className="stroke-time-now stroke-2" />}
      </svg>
      <div aria-hidden className="relative mt-1 h-4 text-sm tabular-nums text-ink-muted">
        {hours.map((hour, index) => <Place key={index} at={index / (hours.length - 1)} className={index === 0 ? "nx-ruler-first" : index === hours.length - 1 ? "nx-ruler-last" : ""}>{hour}</Place>)}
      </div>
    </div>
  );
}

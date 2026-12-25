"use client";

import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { IconButton } from "./IconButton";

const WEEK = 7;
const SHOWN = 6 * WEEK;
const iso = (date: Date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
const at = (day: string) => new Date(`${day}T12:00`);
const moved = (day: string, count: number) => { const date = at(day); date.setDate(date.getDate() + count); return iso(date); };
const STEPS: Readonly<Record<string, number>> = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -WEEK, ArrowDown: WEEK };

/** A month to pick a day from. One day is a Tab stop; the arrow keys go to the others. */
export function Month({ value, today, previous, next, min, onPick }: { /** The first day that can be picked. */ min?: string; value: string | null; today: string; previous: string; next: string; onPick: (day: string) => void }) {
  const [on, setOn] = useState(value ?? today);
  const grid = useRef<HTMLDivElement>(null);
  const byKey = useRef(false);
  useEffect(() => { if (value) setOn(value); }, [value]);
  useEffect(() => {
    if (!byKey.current) return;
    byKey.current = false;
    grid.current?.querySelector<HTMLElement>(`[data-day="${on}"]`)?.focus();
  }, [on]);
  const month = on.slice(0, 7);
  const first = at(`${month}-01`);
  const start = moved(`${month}-01`, -((first.getDay() + 6) % WEEK));
  const days = Array.from({ length: SHOWN }, (_, index) => moved(start, index));
  const turn = (count: number) => { const date = at(`${month}-01`); date.setMonth(date.getMonth() + count); setOn(iso(date)); };
  const onKey = (event: KeyboardEvent) => {
    const step = STEPS[event.key];
    if (!step) return;
    event.preventDefault();
    byKey.current = true;
    setOn(moved(on, step));
  };
  const letters = new Intl.DateTimeFormat(undefined, { weekday: "narrow" });
  const full = new Intl.DateTimeFormat(undefined, { weekday: "long", day: "numeric", month: "long" });
  const name = new Intl.DateTimeFormat(undefined, { month: "long", ...(month.slice(0, 4) === today.slice(0, 4) ? {} : { year: "numeric" }) }).format(first);
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center justify-between">
        <span aria-live="polite" className="px-2 font-serif text-lg text-ink-primary">{name}</span>
        <span className="flex"><IconButton icon="chevronLeft" label={previous} onClick={() => turn(-1)} /><IconButton icon="chevronRight" label={next} onClick={() => turn(1)} /></span>
      </div>
      <div ref={grid} role="group" aria-label={name} onKeyDown={onKey} className="grid grid-cols-7 text-center text-md tabular-nums">
        {days.slice(0, WEEK).map((day) => <span key={day} aria-hidden className="py-1 text-sm text-ink-muted">{letters.format(at(day))}</span>)}
        {days.map((day) => (
          <button key={day} type="button" disabled={Boolean(min && day < min)} data-day={day} tabIndex={day === on ? 0 : -1} aria-label={full.format(at(day))} aria-pressed={day === value} onClick={() => { setOn(day); onPick(day); }} className={`focus-ring h-control rounded-md transition-colors duration-fast disabled:cursor-not-allowed disabled:opacity-60 ${day === value ? "bg-accent-fill font-medium text-accent-fillOn" : `hover:bg-hover ${day === today ? "font-medium text-time-now" : day < today || !day.startsWith(month) ? "text-ink-muted" : "text-ink-primary"}`}`}>
            {Number(day.slice(8))}
          </button>
        ))}
      </div>
    </div>
  );
}

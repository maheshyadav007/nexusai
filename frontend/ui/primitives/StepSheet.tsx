"use client";

import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "@/ui/icons";
import { ChoiceMark } from "./Checkbox";
import { Dialog } from "./Dialog";
import { ROW_SIZE } from "./rowSize";

export interface SheetStep {
  name: string;
  content: ReactNode;
  // Not reachable yet: shown faded, and its name does nothing.
  disabled?: boolean;
}

/** A dialog of several choices as one fixed-size sheet: step names on top with a line under the
 *  current one, the steps sliding sideways under them, and a footer that stays put. A finished
 *  step's name goes back to it. Every screen with a dialog like this uses this one. */
export function StepSheet({ title, description, open, onOpenChange, steps, step, onStep, footer, testId }: { title: string; description?: string; open: boolean; onOpenChange: (open: boolean) => void; steps: readonly SheetStep[]; step: number; onStep: (step: number) => void; footer: ReactNode; testId?: string }) {
  const names = useRef<(HTMLButtonElement | null)[]>([]);
  const [bar, setBar] = useState({ left: 0, width: 0 });
  useLayoutEffect(() => {
    const current = names.current[step];
    if (current) setBar({ left: current.offsetLeft, width: current.offsetWidth });
  }, [step, open, steps.length]);
  // Placed by live measurements and the step number, which only a style can carry.
  const under = { transform: `translateX(${bar.left}px)`, width: bar.width };
  const slide = { transform: `translateX(${-100 * step}%)` };
  return (
    <Dialog title={title} {...(description ? { description } : {})} open={open} onOpenChange={onOpenChange}>
      <div data-testid={testId} className="-mt-2 flex flex-col">
        <nav aria-label={title} className="relative flex gap-4">
          {steps.map((item, index) => {
            const done = index < step;
            const current = index === step;
            return (
              <button
                key={item.name}
                ref={(node) => { names.current[index] = node; }}
                type="button"
                disabled={item.disabled || current}
                aria-current={current ? "step" : undefined}
                onClick={() => onStep(index)}
                className={`focus-ring flex items-center gap-2 rounded-sm pb-2 pt-1 text-md text-ink-primary transition-opacity duration-normal ${current ? "" : item.disabled && !done ? "opacity-30" : item.disabled ? "opacity-60" : "opacity-60 hover:opacity-100"}`}
              >
                <span aria-hidden className={`grid h-4 w-4 place-items-center rounded-full text-xs tabular-nums leading-none ${done ? "bg-ink-primary text-surface-raised" : "border border-line-strong"}`}>{index + 1}</span>
                {item.name}
              </button>
            );
          })}
          <span aria-hidden {...{ style: under }} className="absolute bottom-0 left-0 h-px rounded-full bg-ink-primary pb-px transition-transform duration-normal motion-reduce:transition-none" />
        </nav>
        <div className="h-step-pane overflow-hidden">
          <div {...{ style: slide }} className="flex h-full transition-transform duration-normal motion-reduce:transition-none">
            {steps.map((item, index) => (
              <section key={item.name} aria-label={item.name} aria-hidden={index !== step || undefined} inert={index !== step || undefined} className="h-full w-full flex-none overflow-y-auto px-1 py-3">
                {item.content}
              </section>
            ))}
          </div>
        </div>
        <footer className="flex items-center gap-2 pt-3">{footer}</footer>
      </div>
    </Dialog>
  );
}

/** One row in a step: a tick (pick any) or a place (pick one, washed when picked), what it is, and
 *  a quiet count or note at the end. The whole row is the button. With no picked it only opens its
 *  fold, and has no tick. some: only part of what's in it is ticked. opens: a menu beside it. */
export function SheetOption({ label, picked, some = false, opens = false, multiple, onPick, lead, note, indent = false, disabled = false, fold }: { label: ReactNode; picked?: boolean; some?: boolean; opens?: boolean; multiple: boolean; onPick?: () => void; lead?: ReactNode; note?: ReactNode; indent?: boolean; disabled?: boolean; fold?: { open: boolean; toggle: () => void; label: string } }) {
  const row = (
    <button
      type="button"
      {...(picked === undefined ? { "aria-expanded": fold?.open } : { role: multiple ? "checkbox" : "radio", "aria-checked": !picked && some ? "mixed" as const : picked })}
      {...(opens ? { "aria-haspopup": "dialog" as const } : {})}
      disabled={disabled}
      onClick={onPick}
      className={`focus-ring flex w-full items-center rounded-md text-left transition-colors duration-fast disabled:cursor-not-allowed disabled:opacity-40 ${ROW_SIZE} ${indent ? "pl-7" : ""} ${fold ? "pr-7" : ""} ${picked && !multiple ? "bg-selected" : "hover:bg-surface-sunken"}`}
    >
      {lead ?? (picked === undefined ? <span className="w-4 shrink-0" /> : <ChoiceMark multiple={multiple} checked={picked} some={some} />)}
      <span className="min-w-0 flex-1 truncate">{label}</span>
      {note !== undefined ? <span className="shrink-0 text-sm tabular-nums text-ink-muted">{note}</span> : null}
      {opens ? <Icon name="chevronRight" aria-hidden className="h-3 w-3 shrink-0 text-ink-muted" /> : null}
    </button>
  );
  if (!fold) return row;
  // A row holding others folds them with the arrow at its end, as in the sidebar.
  return (
    <div className="relative">
      {row}
      <button type="button" aria-label={fold.label} aria-expanded={fold.open} onClick={fold.toggle} className="focus-ring absolute inset-y-0 right-0 flex w-7 items-center justify-center rounded-md text-ink-muted hover:text-ink-primary">
        <Icon name="chevronDown" aria-hidden className={`h-3 w-3 transition-transform duration-fast ${fold.open ? "" : "-rotate-90"}`} />
      </button>
    </div>
  );
}

"use client";

import * as RadixCheckbox from "@radix-ui/react-checkbox";
import { useId } from "react";
import { Icon } from "@/ui/icons";
import { Tick } from "./Motion";

export function Checkbox({ label, hideLabel = false, checked, disabled, onChange }: { label: string; hideLabel?: boolean; checked: boolean; disabled?: boolean; onChange: (checked: boolean) => void }) {
  const id = useId();
  return (
    // Relative, so a hidden label stays inside the box that scrolls instead of stretching the page.
    <div className="relative flex items-center gap-2">
      <RadixCheckbox.Root id={id} {...(hideLabel ? { "aria-label": label } : {})} checked={checked} {...(disabled === undefined ? {} : { disabled })} onCheckedChange={(next) => onChange(next === true)} className="focus-ring flex h-4 w-4 items-center justify-center rounded-xs border border-line-strong bg-surface-raised text-ink-inverse transition-colors duration-fast disabled:opacity-60 data-[state=checked]:border-ink-primary data-[state=checked]:bg-ink-primary">
        <RadixCheckbox.Indicator>
          <Tick>
            <Icon name="check" className="h-3 w-3" />
          </Tick>
        </RadixCheckbox.Indicator>
      </RadixCheckbox.Root>
      {/* Hidden, the name is the box's own, not text on the page that searching it would find. */}
      {hideLabel ? null : (
        <label htmlFor={id} className="text-md text-ink-primary">
          {label}
        </label>
      )}
    </div>
  );
}

/** The mark beside an option a button picks: a box for pick any, a ring with a dot for pick one. Drawn,
 * not a control, since the whole option is the button. Looks the same as Checkbox when ticked. */
/** some: not itself ticked, but something in it is. */
export function ChoiceMark({ multiple, checked, some = false }: { multiple: boolean; checked: boolean; some?: boolean }) {
  return (
    <span aria-hidden="true" className={`flex h-4 w-4 shrink-0 items-center justify-center border text-ink-inverse transition-colors duration-fast ${multiple ? "rounded-xs" : "rounded-full"} ${checked ? "border-ink-primary bg-ink-primary" : "border-line-strong bg-surface-raised"}`}>
      {checked ? multiple ? <Icon name="check" className="h-3 w-3" /> : <span className="h-2 w-2 rounded-full bg-ink-inverse" /> : some ? <span className="h-px w-2 bg-ink-primary" /> : null}
    </span>
  );
}

/** The round tick beside a to-do. Its label is for screen readers, since the row already shows it. */
export function RoundCheck({ label, checked, onChange }: { label: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <RadixCheckbox.Root aria-label={label} checked={checked} onCheckedChange={(next) => onChange(next === true)} className={`focus-ring press flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${checked ? "border-status-success bg-status-success text-surface-raised" : "border-line-strong hover:border-ink-muted"}`}>
      <RadixCheckbox.Indicator asChild>
        <Tick>
          <Icon name="check" className="h-3 w-3" />
        </Tick>
      </RadixCheckbox.Indicator>
    </RadixCheckbox.Root>
  );
}

/** Where a tick would be, for something the AI suggested: dashed, and not a box to tick. It
 *  becomes the person's own, and tickable, only once they accept it. */
export function SuggestedCheck({ label, round = false, onAccept }: { label: string; round?: boolean; onAccept?: () => void }) {
  if (onAccept) return <button type="button" aria-label={label} onClick={onAccept} className="focus-ring press group/keep flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-dashed border-ink-faint text-ink-secondary hover:border-solid hover:border-ink-muted"><Icon name="check" className="h-3 w-3 opacity-0 group-hover/keep:opacity-100 group-focus-visible/keep:opacity-100" /></button>;
  return <span role="img" aria-label={label} className={`flex h-4 w-4 shrink-0 border border-dashed border-ink-faint ${round ? "rounded-full" : "rounded-sm"}`} />;
}

/** The round mark beside a step: open, being worked on (a dot), or done. Pressed, it ticks the step
 *  or takes that back; without `onChange` it only shows. */
export function StepMark({ label, state, onChange }: { label: string; state: "open" | "current" | "done"; onChange?: (done: boolean) => void }) {
  const done = state === "done";
  const look = `flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${done ? "border-ink-primary bg-ink-primary text-surface-raised" : state === "current" ? "border-ink-primary" : "border-line-strong"}`;
  const mark = done ? <Tick><Icon name="check" className="h-3 w-3" /></Tick> : state === "current" ? <span className="h-2 w-2 rounded-full bg-ink-primary" /> : null;
  if (!onChange) return <span aria-hidden="true" className={look}>{mark}</span>;
  return <button type="button" role="checkbox" aria-checked={done} aria-label={label} onClick={() => onChange(!done)} className={`focus-ring press ${look} ${done ? "" : "hover:border-ink-muted"}`}>{mark}</button>;
}

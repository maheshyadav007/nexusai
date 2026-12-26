"use client";

import * as RadixPopover from "@radix-ui/react-popover";
import { useCallback, useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { Icon } from "@/ui/icons";
import { t } from "@/ui/strings";
import { controlClass } from "./Input";
import { halfHours, timesFor } from "./timeText";

// Where the list opens when no time is chosen yet.
const START = "09:00";

/** Scrolls the list so the row the keys are on is in its middle. */
function centre(rows: HTMLUListElement | null) {
  const row = rows?.querySelector<HTMLElement>("[data-on]");
  if (rows && row) rows.scrollTop = row.offsetTop - (rows.clientHeight - row.offsetHeight) / 2;
}

/** A time to pick from a list or type in any way ("11:20", "3pm"), in place of the browser's own
 *  picker (2026-12-26). `value` is "HH:MM" or empty; `format` writes one the person's way. A click,
 *  typing or the down arrow opens the list, and an empty field then says that any time can be typed; Enter or leaving the field takes what's typed. */
export function TimeInput({ id, label, value, format, invalid = false, describedBy, onChange }: { id?: string | undefined; label?: string | undefined; value: string; format: (time: string) => string; invalid?: boolean; describedBy?: string | undefined; onChange: (time: string) => void }) {
  const list = useId();
  const field = useRef<HTMLInputElement>(null);
  const box = useRef<HTMLUListElement>(null);
  const [typed, setTyped] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [on, setOn] = useState(0);
  const twelve = !format("13:00").includes("13");
  const optionsOf = (text: string | null) => (text === null ? halfHours(value) : timesFor(text, twelve));
  const options = optionsOf(typed);
  const shown = open && options.length > 0;
  const show = () => { if (!open) { setOn(Math.max(0, optionsOf(typed).indexOf(typed === null ? value || START : ""))); setOpen(true); } };
  const take = (time: string | undefined) => {
    setTyped(null);
    setOpen(false);
    if (time && time !== value) onChange(time);
  };
  // The one the keys are on stays in view, in the middle: as the list appears, and as they move.
  useLayoutEffect(() => centre(box.current), [on]);
  const appear = useCallback((rows: HTMLUListElement | null) => { box.current = rows; centre(rows); }, []);
  const onKey = (event: KeyboardEvent) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!shown) return show();
      setOn((on + (event.key === "ArrowDown" ? 1 : options.length - 1)) % options.length);
    } else if (event.key === "Enter" && (shown || typed !== null)) {
      event.preventDefault();
      take(options[on]);
    } else if (event.key === "Escape" && (shown || typed !== null)) {
      // Only the list, not what it's in.
      event.preventDefault();
      event.stopPropagation();
      take(undefined);
    }
  };
  return (
    <RadixPopover.Root open={shown} onOpenChange={(next) => { if (!next) setOpen(false); }}>
      <RadixPopover.Anchor asChild>
        <span className="relative block w-full">
          <input
            ref={field} id={id} type="text" role="combobox" autoComplete="off" spellCheck={false}
            aria-label={label} aria-describedby={describedBy} aria-invalid={invalid || undefined} aria-expanded={shown} aria-controls={shown ? list : undefined} aria-autocomplete="list" aria-activedescendant={shown ? `${list}-${on}` : undefined}
            value={typed ?? (value ? format(value) : "")} placeholder={t(open ? "time.type" : "time.none")}
            onClick={() => { field.current?.select(); show(); }}
            onChange={(event) => { setTyped(event.target.value); setOn(0); setOpen(true); }}
            onKeyDown={onKey}
            onBlur={() => take(typed === null ? undefined : options[0])}
            className={`${controlClass(invalid)} pr-6 tabular-nums`}
          />
          <Icon name="chevronDown" className="pointer-events-none absolute inset-y-0 right-3 my-auto h-4 w-4" />
        </span>
      </RadixPopover.Anchor>
      <RadixPopover.Portal>
        <RadixPopover.Content
          align="start" sideOffset={4} collisionPadding={16}
          onOpenAutoFocus={(event) => event.preventDefault()} onCloseAutoFocus={(event) => event.preventDefault()}
          onInteractOutside={(event) => { if (field.current?.parentElement?.contains(event.target as Node)) event.preventDefault(); }}
          // A press in the list leaves the focus, and what's typed, in the field.
          onMouseDown={(event) => event.preventDefault()}
          className="time-list from-trigger z-float animate-pop-in overflow-hidden rounded-md border border-line-subtle bg-surface-raised text-ink-primary shadow-overlay data-[state=closed]:animate-pop-out"
        >
          <ul ref={appear} id={list} role="listbox" aria-label={t("time.list")} className="time-rows relative overflow-y-auto overscroll-contain p-1">
            {options.map((time, index) => (
              <li
                key={time} id={`${list}-${index}`} role="option" data-on={index === on || undefined} aria-selected={time === value} onClick={() => take(time)}
                className={`flex h-control cursor-default items-center rounded-md px-2 text-md tabular-nums transition-colors duration-fast ${time === value ? "bg-accent-fill font-medium text-accent-fillOn" : `hover:bg-hover ${index === on ? "bg-hover" : ""}`}`}
              >{format(time)}</li>
            ))}
          </ul>
        </RadixPopover.Content>
      </RadixPopover.Portal>
    </RadixPopover.Root>
  );
}

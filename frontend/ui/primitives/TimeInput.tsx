"use client";

import * as RadixPopover from "@radix-ui/react-popover";
import { useCallback, useId, useRef, useState, type KeyboardEvent } from "react";
import { Icon } from "@/ui/icons";
import { t } from "@/ui/strings";
import { controlClass } from "./Input";
import { hoursOf, minutesOf, stepped, timesFor, withHalf } from "./timeText";

// Where the columns open when no time is chosen yet.
const START = "09:00";

interface Choice { time: string; label: string; picked: boolean }

/** One column: what's picked in it is in its middle as it opens. */
function Column({ label, near, choices, onPick }: { label: string; near: number; choices: readonly Choice[]; onPick: (time: string) => void }) {
  const appear = useCallback((rows: HTMLUListElement | null) => {
    const row = rows?.children[near] as HTMLElement | undefined;
    if (rows && row) rows.scrollTop = row.offsetTop - (rows.clientHeight - row.offsetHeight) / 2;
  }, [near]);
  return (
    <ul ref={appear} role="listbox" aria-label={label} className="time-rows relative min-w-0 flex-1 overflow-y-auto overscroll-contain p-1">
      {choices.map(({ time, label: words, picked }) => (
        <li
          key={words} role="option" aria-selected={picked} onClick={() => onPick(time)}
          className={`flex h-control cursor-default items-center justify-center rounded-md text-md tabular-nums transition-colors duration-fast ${picked ? "bg-accent-fill font-medium text-accent-fillOn" : "hover:bg-hover"}`}
        >{words}</li>
      ))}
    </ul>
  );
}

/** A time to pick as an hour, minutes and AM or PM, or to type in any way ("11:20", "3pm"), in place
 *  of the browser's own picker (2026-12-26). `value` is "HH:MM" or empty; `format` writes one the
 *  person's way. The columns follow what's typed. Enter or leaving the field takes it. */
export function TimeInput({ id, label, value, format, invalid = false, describedBy, onChange }: { id?: string | undefined; label?: string | undefined; value: string; format: (time: string) => string; invalid?: boolean; describedBy?: string | undefined; onChange: (time: string) => void }) {
  const list = useId();
  const field = useRef<HTMLInputElement>(null);
  const [typed, setTyped] = useState<string | null>(null);
  const [draft, setDraft] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const twelve = !format("13:00").includes("13");
  const now = typed === null ? draft ?? value : timesFor(typed, twelve)[0] ?? "";
  const from = now || START;
  const pick = (time: string) => { setTyped(null); setDraft(time); setOpen(true); };
  const finish = (time: string) => {
    setTyped(null);
    setDraft(null);
    setOpen(false);
    if (time && time !== value) onChange(time);
  };
  const onKey = (event: KeyboardEvent) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (open) pick(now ? stepped(now, event.key === "ArrowDown" ? 1 : -1) : START);
      else setOpen(true);
    } else if (event.key === "Enter" && (open || typed !== null)) {
      event.preventDefault();
      finish(now);
    } else if (event.key === "Escape" && (open || typed !== null)) {
      // Only the columns, not what they're in.
      event.preventDefault();
      event.stopPropagation();
      finish("");
    }
  };
  const hours = hoursOf(from, twelve, !now).map((time) => ({ time, label: twelve ? String(Number(time.slice(0, 2)) % 12 || 12) : time.slice(0, 2), picked: Boolean(now) && time === now }));
  const minutes = minutesOf(from).map((time) => ({ time, label: time.slice(3), picked: time === now }));
  const halves = (["am", "pm"] as const).map((half) => ({ time: withHalf(from, half), label: t(`time.${half}`), picked: withHalf(from, half) === now }));
  return (
    <RadixPopover.Root open={open} onOpenChange={(next) => { if (!next) finish(now); }}>
      <RadixPopover.Anchor asChild>
        <span className="relative block w-full">
          <input
            ref={field} id={id} type="text" role="combobox" autoComplete="off" spellCheck={false}
            aria-label={label} aria-describedby={describedBy} aria-invalid={invalid || undefined} aria-expanded={open} aria-controls={open ? list : undefined} aria-haspopup="dialog"
            value={typed ?? (now ? format(now) : "")} placeholder={open ? t("time.type") : t("time.none")}
            onClick={() => { field.current?.select(); setOpen(true); }}
            onChange={(event) => { setTyped(event.target.value); setOpen(true); }}
            onKeyDown={onKey}
            onBlur={() => finish(now)}
            className={`${controlClass(invalid)} pr-6 tabular-nums`}
          />
          <Icon name="chevronDown" className="pointer-events-none absolute inset-y-0 right-3 my-auto h-4 w-4" />
        </span>
      </RadixPopover.Anchor>
      <RadixPopover.Portal>
        <RadixPopover.Content
          id={list} aria-label={t("time.list")} align="start" sideOffset={4} collisionPadding={16}
          onOpenAutoFocus={(event) => event.preventDefault()} onCloseAutoFocus={(event) => event.preventDefault()}
          onInteractOutside={(event) => { if (field.current?.parentElement?.contains(event.target as Node)) event.preventDefault(); }}
          // A press in the columns leaves the focus, and what's typed, in the field.
          onMouseDown={(event) => event.preventDefault()}
          className="time-list from-trigger z-float flex animate-pop-in divide-x divide-line-subtle overflow-hidden rounded-md border border-line-subtle bg-surface-raised text-ink-primary shadow-overlay data-[state=closed]:animate-pop-out"
        >
          <Column label={t("time.hour")} near={hours.findIndex(({ time }) => time.slice(0, 2) === from.slice(0, 2))} choices={hours} onPick={pick} />
          <Column label={t("time.minute")} near={Math.max(0, minutes.findIndex(({ time }) => time === from))} choices={minutes} onPick={pick} />
          {twelve ? <Column label={t("time.half")} near={0} choices={halves} onPick={pick} /> : null}
        </RadixPopover.Content>
      </RadixPopover.Portal>
    </RadixPopover.Root>
  );
}

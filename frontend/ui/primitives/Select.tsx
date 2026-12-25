"use client";

import * as RadixSelect from "@radix-ui/react-select";
import type { ComponentProps } from "react";
import { Icon } from "@/ui/icons";
import { controlClass } from "./Input";

export interface SelectOption {
  value: string;
  label: string;
  /** Draws the option in this brief font (an id from LETTER_FONTS), so it shows itself. */
  letterFont?: string;
}

/** bare: no border of its own, for a Select set inside a bordered row (a rule line). line: a fact in a
 *  row of facts, as wide as its words, which start where the other facts do. */
export function Select({ id, label, value, options, placeholder, invalid = false, disabled, describedBy, onChange, quiet = false, bare = false, line = false }: { quiet?: boolean; bare?: boolean; line?: boolean; id?: string; label?: string; value?: string; options: readonly SelectOption[]; placeholder?: string; invalid?: boolean; disabled?: boolean; describedBy?: string; onChange: (value: string) => void }) {
  return (
    <RadixSelect.Root {...(value === undefined ? {} : { value })} onValueChange={onChange} {...(disabled === undefined ? {} : { disabled })}>
      <RadixSelect.Trigger id={id} aria-label={label} aria-describedby={describedBy} aria-invalid={invalid || undefined} className={line ? "focus-ring -ml-3 inline-flex h-control w-fit max-w-full items-center gap-2 rounded-md px-3 text-md text-ink-primary transition-colors duration-fast hover:bg-hover" : quiet ? "focus-ring inline-flex max-w-full items-center gap-1 rounded-md px-2 py-1 text-sm text-ink-secondary transition-colors duration-fast hover:bg-hover hover:text-ink-primary" : bare ? "focus-ring flex h-full min-h-control w-full whitespace-nowrap items-center justify-between gap-2 rounded-md px-3 text-left text-md text-ink-primary transition-colors duration-fast hover:bg-hover" : `${controlClass(invalid)} flex items-center justify-between gap-2 text-left`}>
        <span className="min-w-0 truncate">
          <RadixSelect.Value {...(placeholder ? { placeholder } : {})} />
        </span>
        <RadixSelect.Icon>
          <Icon name="chevronDown" className={quiet || line ? "h-3 w-3 shrink-0" : "h-4 w-4 shrink-0"} />
        </RadixSelect.Icon>
      </RadixSelect.Trigger>
      <RadixSelect.Portal>
        <RadixSelect.Content position="popper" sideOffset={4} collisionPadding={16} className="from-trigger z-float w-popover max-w-full animate-pop-in rounded-md data-[state=closed]:animate-pop-out border border-line-subtle bg-surface-raised p-1 text-ink-primary shadow-overlay">
          <RadixSelect.Viewport>
            {options.map((option) => (
              <RadixSelect.Item key={option.value} value={option.value} className="flex cursor-default items-center justify-between gap-2 rounded-sm px-2 py-1 text-md outline-none data-[highlighted]:bg-selected">
                <RadixSelect.ItemText>{option.letterFont ? <span data-letter-font-preview={option.letterFont} className="font-letter">{option.label}</span> : option.label}</RadixSelect.ItemText>
                <RadixSelect.ItemIndicator>
                  <Icon name="check" />
                </RadixSelect.ItemIndicator>
              </RadixSelect.Item>
            ))}
          </RadixSelect.Viewport>
        </RadixSelect.Content>
      </RadixSelect.Portal>
    </RadixSelect.Root>
  );
}

/** Looks like a Select and opens something else, such as a Popover of ticks. */
export function SelectButton({ label, children, ...props }: Omit<ComponentProps<"button">, "className" | "type"> & { label: string }) {
  return (
    <button type="button" {...props} className={`${controlClass(false)} flex items-center justify-between gap-2 text-left`}>
      <span className="min-w-0 truncate"><span className="sr-only">{label} </span>{children}</span>
      <Icon name="chevronDown" className="h-4 w-4 shrink-0" />
    </button>
  );
}

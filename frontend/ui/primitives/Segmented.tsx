"use client";

import * as RadioGroup from "@radix-ui/react-radio-group";
import { useId, type ReactNode } from "react";
import { ActiveMark } from "./Motion";

export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
  /** Shown, but can't be chosen; say why next to it. */
  disabled?: boolean;
  /** A small picture of the option above its label, when the options are visual (density, size). */
  preview?: ReactNode;
}

export function Segmented<T extends string>({ label, hideLabel = false, value, options, onChange }: { label: string; hideLabel?: boolean; value: T | undefined; options: readonly SegmentedOption<T>[]; onChange: (value: T) => void }) {
  const thumb = useId();
  return (
    <div className={`flex flex-wrap items-center gap-3 ${hideLabel ? "justify-end" : "justify-between"}`}>
      {hideLabel ? null : <span className="text-md text-ink-secondary">{label}</span>}
      <RadioGroup.Root
        aria-label={label}
        value={value ?? ""}
        onValueChange={(next) => onChange(next as T)}
        className="inline-flex gap-px rounded-md bg-surface-sunken p-px"
      >
        {options.map((option) => (
          <RadioGroup.Item
            key={option.value}
            value={option.value}
            {...(option.disabled ? { disabled: true } : {})}
            className={`focus-ring relative rounded-md px-3 text-sm text-ink-secondary transition-colors duration-fast hover:text-ink-primary data-[state=checked]:font-medium data-[state=checked]:text-ink-primary data-[disabled]:cursor-not-allowed data-[disabled]:text-ink-faint data-[disabled]:hover:text-ink-faint ${option.preview ? "flex min-w-rail flex-col items-center gap-1 py-2" : "py-1"}`}
          >
            {value === option.value ? <ActiveMark group={thumb} /> : null}
            {option.preview ? <span aria-hidden className="relative flex h-5 items-end">{option.preview}</span> : null}
            <span className="relative">{option.label}</span>
          </RadioGroup.Item>
        ))}
      </RadioGroup.Root>
    </div>
  );
}

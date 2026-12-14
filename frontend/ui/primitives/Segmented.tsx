"use client";

import * as RadioGroup from "@radix-ui/react-radio-group";
import { useId, type ReactNode } from "react";
import { Icon, type IconName } from "@/ui/icons";
import { ActiveMark } from "./Motion";
import { Tooltip } from "./Tooltip";

export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
  /** Shown, but can't be chosen; say why next to it. */
  disabled?: boolean;
  /** A small picture of the option above its label, when the options are visual (density, size). */
  preview?: ReactNode;
  /** An icon in place of the label; the label becomes its tooltip and accessible name. */
  icon?: IconName;
}

/** fill: as tall as the row it sits in, to line up with a search box and a button beside it. */
export function Segmented<T extends string>({ label, hideLabel = false, value, options, onChange, fill = false }: { label: string; hideLabel?: boolean; value: T | undefined; options: readonly SegmentedOption<T>[]; onChange: (value: T) => void; fill?: boolean }) {
  const thumb = useId();
  return (
    <div className={`flex flex-wrap gap-3 ${fill ? "items-stretch self-stretch" : "items-center"} ${hideLabel ? "justify-end" : "justify-between"}`}>
      {hideLabel ? null : <span className="text-md text-ink-secondary">{label}</span>}
      <RadioGroup.Root
        aria-label={label}
        value={value ?? ""}
        onValueChange={(next) => onChange(next as T)}
        className={`inline-flex gap-px rounded-md bg-surface-sunken p-px ${options.some((option) => option.preview) ? "" : "h-control items-stretch"}`}
      >
        {options.map((option) => {
          const item = (
          <RadioGroup.Item
            key={option.value}
            value={option.value}
            {...(option.disabled ? { disabled: true } : {})}
            className={`focus-ring relative rounded-md px-3 text-md text-ink-secondary transition-colors duration-fast hover:text-ink-primary data-[state=checked]:font-medium data-[state=checked]:text-ink-primary data-[disabled]:cursor-not-allowed data-[disabled]:text-ink-faint data-[disabled]:hover:text-ink-faint ${option.preview ? "flex min-w-rail flex-col items-center gap-1 py-2" : option.icon ? "flex items-center px-2" : "flex items-center"}`}
          >
            {value === option.value ? <ActiveMark group={thumb} /> : null}
            {option.preview ? <span aria-hidden className="relative flex h-5 items-end">{option.preview}</span> : null}
            {option.icon ? <span className="relative flex"><Icon name={option.icon} /><span className="sr-only">{option.label}</span></span> : <span className="relative">{option.label}</span>}
          </RadioGroup.Item>
          );
          return option.icon ? <Tooltip key={option.value} content={option.label}>{item}</Tooltip> : item;
        })}
      </RadioGroup.Root>
    </div>
  );
}

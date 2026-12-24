"use client";

import * as RadioGroup from "@radix-ui/react-radio-group";
import { useId, type ReactNode } from "react";
import { ActiveMark } from "./Motion";

export interface Tile<T extends string> {
  value: T;
  label: string;
  /** A small preview of what choosing this looks like. */
  preview: ReactNode;
  /** A second, quieter line under the label, such as which fonts a pair uses. */
  detail?: string;
}

/** Choices that are easier to see than to read, like themes. `swatch` is for colours: the dot is
 *  the whole preview, with no tile around it. `icon` is for small pictures: their names are read,
 *  not shown. Chosen shows as an ink ring, never the accent. */
export function TileGroup<T extends string>({ label, value, tiles, onChange, shape = "tile" }: { label: string; value: T | undefined; tiles: readonly Tile<T>[]; onChange: (value: T) => void; shape?: "tile" | "swatch" | "icon" }) {
  const ring = useId();
  return (
    <RadioGroup.Root aria-label={label} value={value ?? ""} onValueChange={(next) => onChange(next as T)} className={shape === "icon" ? "grid grid-cols-6 gap-1" : "flex flex-wrap gap-3"}>
      {tiles.map((tile) => (
        <RadioGroup.Item key={tile.value} value={tile.value} {...(shape === "icon" ? { "aria-label": tile.label } : {})} className={`focus-ring group relative flex flex-col gap-2 text-sm ${shape === "icon" ? "h-control items-center justify-center rounded-md text-ink-secondary hover:bg-hover" : shape === "swatch" ? "w-rail items-center" : "items-start rounded-md p-1 text-left"}`}>
          {value === tile.value ? <ActiveMark group={ring} className={shape === "swatch" ? "swatch-ring absolute left-1/2 top-0 h-5 w-5 -translate-x-1/2 rounded-full" : "absolute inset-0 rounded-md border-2 border-ink-primary"} /> : null}
          <span className="relative">{tile.preview}</span>
          {shape === "icon" ? null : <span className="relative flex flex-col px-1 pb-1">
            <span className="whitespace-nowrap text-ink-secondary transition-colors duration-fast group-data-[state=checked]:font-medium group-data-[state=checked]:text-ink-primary">{tile.label}</span>
            {tile.detail ? <span className="text-xs text-ink-muted">{tile.detail}</span> : null}
          </span>}
        </RadioGroup.Item>
      ))}
    </RadioGroup.Root>
  );
}

/** Choices that need a sentence each, such as how much the agent may do. */
export function ChoiceCards<T extends string>({ label, value, choices, onChange }: { label: string; value: T | undefined; choices: readonly { value: T; label: string; description: string }[]; onChange: (value: T) => void }) {
  const ring = useId();
  return (
    <RadioGroup.Root aria-label={label} value={value ?? ""} onValueChange={(next) => onChange(next as T)} className="flex flex-col gap-2">
      {choices.map((choice) => (
        <RadioGroup.Item key={choice.value} value={choice.value} className="focus-ring press relative flex flex-col gap-1 rounded-md bg-surface-sunken p-3 text-left hover:bg-hover">
          {value === choice.value ? <ActiveMark group={ring} className="absolute inset-0 rounded-md border-2 border-ink-primary" /> : null}
          <span className="relative text-md font-medium text-ink-primary">{choice.label}</span>
          <span className="relative text-sm text-ink-muted">{choice.description}</span>
        </RadioGroup.Item>
      ))}
    </RadioGroup.Root>
  );
}

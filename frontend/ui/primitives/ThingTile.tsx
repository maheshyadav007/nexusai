import type { ReactNode } from "react";
import { BarIcon, Icon, type IconName } from "@/ui/icons";
import { Pressable } from "./Pressable";

export type ThingLook = { kind: "icon"; icon: IconName } | { kind: "page" } | { kind: "table" } | { kind: "picture"; src: string };

// A small sheet with lines or cells, drawn, so a file reads as a file at a glance.
const LINES = [14, 20, 20, 17, 20, 10];
function Sheet({ table }: { table: boolean }) {
  return (
    <svg data-theme="nexus-light" aria-hidden viewBox="0 0 28 36" className="paper h-6 w-5 shrink-0 rounded-xs bg-surface-raised shadow-raised">
      {table
        ? Array.from({ length: 15 }, (_, cell) => <rect key={cell} x={4 + (cell % 3) * 7} y={7 + Math.floor(cell / 3) * 5} width="6" height="3" className={cell < 3 ? "fill-ink-secondary" : "fill-ink-faint"} />)
        : LINES.map((width, line) => <rect key={line} x="4" y={7 + line * 4} width={width} height={line ? 1 : 2} className={line ? "fill-ink-faint" : "fill-ink-primary"} />)}
    </svg>
  );
}

function Look({ look }: { look: ThingLook }) {
  if (look.kind === "picture") return <span aria-hidden className="h-6 w-6 shrink-0 overflow-hidden rounded-xs bg-surface-sunken">{/* eslint-disable-next-line @next/next/no-img-element -- the person's own file, from this computer */}<img src={look.src} alt="" className="h-full w-full object-cover" /></span>;
  return <span aria-hidden className="flex h-6 w-6 shrink-0 items-center justify-center text-ink-primary">{look.kind === "icon" ? <BarIcon name={look.icon} /> : <Sheet table={look.kind === "table"} />}</span>;
}

/** One thing put beside a message: what it looks like, its name, and who or where it's from. */
export function ThingTile({ look, title, full, detail, onOpen, onRemove, removeLabel = "" }: { look: ThingLook; title: string; full: string; detail: ReactNode; onOpen?: (() => void) | undefined; onRemove?: (() => void) | undefined; removeLabel?: string }) {
  const body = (
    <>
      <Look look={look} />
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="truncate text-md font-medium text-ink-primary">{title}</span>
        <span className="truncate text-sm text-ink-muted">{detail}</span>
      </span>
    </>
  );
  const shape = "flex w-full min-w-0 items-center gap-2 rounded-md p-1 pr-3 text-left";
  return (
    <div title={full} className="group/tile relative flex min-w-0 rounded-md bg-surface-card">
      {onOpen ? <Pressable onClick={onOpen} className={`${shape} transition-colors duration-fast hover:bg-hover`}>{body}</Pressable> : <span className={shape}>{body}</span>}
      {onRemove ? (
        <Pressable aria-label={removeLabel} onClick={onRemove} className="absolute right-2 top-1/2 flex h-4 w-4 -translate-y-1/2 items-center justify-center rounded-full bg-ink-primary text-ink-inverse opacity-0 transition-opacity duration-fast focus-visible:opacity-100 group-focus-within/tile:opacity-100 group-hover/tile:opacity-100">
          <Icon name="close" className="h-3 w-3" />
        </Pressable>
      ) : null}
    </div>
  );
}

/** Where something held over the box will go. */
export function DropPlace({ label }: { label: string }) {
  return <div data-testid="drop-to-ask" className="pointer-events-none flex h-day items-center justify-center rounded-md border border-dashed border-ink-primary bg-surface-card text-lg text-ink-primary">{label}</div>;
}

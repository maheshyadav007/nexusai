"use client";

import { carriesThreads } from "./mailMoves";
import { useEffect, useId, useState, type ReactNode } from "react";
import appConfig from "@/app.config.json";
import { Icon } from "@/ui/icons";
import { Pressable } from "@/ui/primitives/Pressable";

type Folds = Record<string, boolean>;

function readFolds(): Folds {
  try {
    return JSON.parse(localStorage.getItem(appConfig.storageKeys.sidebarFolds) ?? "{}") as Folds;
  } catch {
    // Storage can be blocked or hold something else; every fold then starts as it's made.
    return {};
  }
}

/** Whether something in the sidebar is unfolded, remembered across visits. It opens by itself
 *  while the page shown is inside it. */
export function useRememberedFold(id: string, startOpen: boolean, holdsActive: boolean) {
  const [open, setOpen] = useState(startOpen);
  useEffect(() => {
    const saved = readFolds()[id];
    if (saved !== undefined) setOpen(saved);
  }, [id]);
  // Closed by hand, it stays closed even with the open page inside, until the page leaves it.
  const [shut, setShut] = useState(false);
  useEffect(() => { if (!holdsActive) setShut(false); }, [holdsActive]);
  const shown = !shut && (open || holdsActive);
  const toggle = () => {
    const next = !shown;
    setOpen(next);
    setShut(!next);
    try {
      localStorage.setItem(appConfig.storageKeys.sidebarFolds, JSON.stringify({ ...readFolds(), [id]: next }));
    } catch {
      // Storage can be blocked; the choice then lasts until reload.
    }
  };
  return { open: shown, toggle };
}

/** A group in the sidebar: a quiet heading like Agent's or Planner's, with its rows under it at
 *  the same level as the rows above. It folds by its heading and remembers, and opens by itself
 *  when the page shown is inside it. */
// Dragging conversations over a folded section opens it, so Archive and Trash can take the drop.
export function SidebarFold({ id, label, actions, open: startOpen = false, remember = true, holdsActive, children }: { id: string; label: string; actions?: ReactNode; open?: boolean; remember?: boolean; holdsActive: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(startOpen);
  const panel = useId();
  useEffect(() => {
    const saved = remember ? readFolds()[id] : undefined;
    if (saved !== undefined) setOpen(saved);
  }, [id, remember]);
  // One that isn't remembered folds again when the page shown leaves it.
  useEffect(() => {
    if (!remember && !holdsActive) setOpen(false);
  }, [remember, holdsActive]);
  // Closed by hand, it stays closed even with the open page inside, until the page leaves it.
  const [shut, setShut] = useState(false);
  useEffect(() => { if (!holdsActive) setShut(false); }, [holdsActive]);
  const shown = !shut && (open || holdsActive);
  const toggle = () => {
    const next = !shown;
    setOpen(next);
    setShut(!next);
    if (!remember) return;
    try {
      localStorage.setItem(appConfig.storageKeys.sidebarFolds, JSON.stringify({ ...readFolds(), [id]: next }));
    } catch {
      // Storage can be blocked; the choice then lasts until reload.
    }
  };
  return (
    // Not a landmark of its own: the list inside is named, and the heading's button says what it folds.
    <div className="flex shrink-0 flex-col gap-1">
      <div className="flex items-center gap-1 pr-1">
        <Pressable aria-expanded={shown} aria-controls={panel} onClick={toggle} onDragEnter={(event) => { if (carriesThreads(event) && !shown) { setOpen(true); setShut(false); } }} className="group flex h-row min-w-0 flex-1 items-center gap-3 rounded-sm px-2 text-left text-xs text-ink-muted transition-colors duration-fast hover:text-ink-primary">
          <span className="flex w-4 shrink-0 justify-center"><Icon name="chevronDown" className={`h-3 w-3 transition duration-fast ${shown ? "" : "-rotate-90"}`} /></span>
          <span className="min-w-0 truncate">{label}</span>
        </Pressable>
        {actions}
      </div>
      {/* Closed, its rows aren't there at all, so nothing hidden can be reached by keyboard. */}
      <div id={panel} hidden={!shown}>
        {shown ? children : null}
      </div>
    </div>
  );
}

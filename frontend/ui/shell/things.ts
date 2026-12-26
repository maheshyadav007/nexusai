"use client";

import { useEffect, useState, type DragEvent } from "react";
import { t, tn, type PluralKey } from "@/ui/strings";

/** One thing to ask Posty about: mail, a document, a room, a web page. */
export interface Attached {
  ref: string;
  label: string;
  /** Who or where it's from. */
  detail?: string;
}

/** As many as one message takes. */
export const MOST_ATTACHED = 20;

const THINGS = "application/x-nexusai-things";
const FILES = "Files";

const has = (event: { dataTransfer: DataTransfer | null }, type: string) => Array.from(event.dataTransfer?.types ?? []).includes(type);

/** Whether what's being dragged can be put beside a message: things from the app, or files. */
export const canAsk = (event: { dataTransfer: DataTransfer | null }) => has(event, THINGS) || has(event, FILES);

export function draggedThings(event: DragEvent): Attached[] {
  try {
    return JSON.parse(event.dataTransfer.getData(THINGS) || "[]") as Attached[];
  } catch {
    return [];
  }
}

const COUNTED: Readonly<Record<string, PluralKey>> = { thread: "drag.mail", document: "drag.documents", room: "drag.rooms" };

/** Starts a drag that can go to Posty, with a small label of how many go instead of a picture of the row. */
export function dragThings(event: DragEvent, things: readonly Attached[]) {
  const kind = things[0]?.ref.split(":")[0] ?? "";
  event.dataTransfer.setData(THINGS, JSON.stringify(things));
  event.dataTransfer.effectAllowed = "copyMove";
  const label = document.createElement("div");
  label.textContent = tn(COUNTED[kind] ?? "drag.things", things.length);
  label.className = "fixed -left-full top-0 rounded-md bg-surface-inverse px-3 py-1 text-sm text-ink-inverse";
  document.body.append(label);
  event.dataTransfer.setDragImage(label, 0, 0);
  setTimeout(() => label.remove());
}

export const mailThing = (row: { id: number; subject: string; sender_name?: string | null }): Attached => ({ ref: `thread:${row.id}`, label: row.subject || t("mail.noSubject"), ...(row.sender_name ? { detail: row.sender_name } : {}) });
export const documentThing = (row: { key: string; name: string }): Attached => ({ ref: `document:${row.key}`, label: row.name });
export const roomThing = (row: { id: number; name: string; source_name: string }): Attached => ({ ref: `room:${row.id}`, label: row.name, detail: row.source_name });

/** Whether something Posty can be asked about is in the air now, so there's a place to drop it. */
export function useDragging(): boolean {
  const [dragging, setDragging] = useState(false);
  useEffect(() => {
    // Not on dragstart: a page that changes in that moment ends the drag before it begins.
    const over = (event: globalThis.DragEvent) => {
      if (canAsk(event)) setDragging(true);
      // A file let go beside a place for it would open instead of the app.
      if (has(event, FILES) && !event.defaultPrevented && event.dataTransfer) {
        event.preventDefault();
        event.dataTransfer.dropEffect = "none";
      }
    };
    const left = (event: globalThis.DragEvent) => { if (!event.relatedTarget) setDragging(false); };
    const done = () => setDragging(false);
    window.addEventListener("dragover", over);
    window.addEventListener("dragleave", left);
    window.addEventListener("drop", done);
    window.addEventListener("dragend", done);
    return () => {
      window.removeEventListener("dragover", over);
      window.removeEventListener("dragleave", left);
      window.removeEventListener("drop", done);
      window.removeEventListener("dragend", done);
    };
  }, []);
  return dragging;
}

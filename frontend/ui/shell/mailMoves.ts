"use client";

import type { DragEvent } from "react";
import { useMoveThread, useSetCategory } from "@/ui/client/mail";
import { useToast } from "@/ui/primitives/Toast";
import { dragThings, mailThing } from "./things";
import { t } from "@/ui/strings";

/** Conversations being dragged: the row, or every ticked row when a ticked one is picked up. */
export interface Dragged {
  id: number;
  subject: string;
  sender_name?: string | null;
  category?: string | null;
  category_source?: string | null;
  why?: string | null;
}

const THREADS = "application/x-nexusai-threads";

export const carriesThreads = (event: DragEvent) => Array.from(event.dataTransfer?.types ?? []).includes(THREADS);

export function draggedThreads(event: DragEvent): Dragged[] {
  try {
    return JSON.parse(event.dataTransfer.getData(THREADS) || "[]") as Dragged[];
  } catch {
    return [];
  }
}

/** Starts the drag: a folder or a bin takes the conversations, Posty takes them to ask about. */
export function startDrag(event: DragEvent, items: readonly Dragged[]) {
  dragThings(event, items.map(mailThing));
  event.dataTransfer.setData(THREADS, JSON.stringify(items));
}

const one = (items: readonly Dragged[]) => (items.length === 1 ? items[0]?.subject || t("mail.noSubject") : null);

/** Archive or delete, then a few seconds of Undo that puts every one back where it was. */
export function useMoveWithUndo() {
  const move = useMoveThread();
  const toast = useToast();
  return (threads: readonly Dragged[], to: "archive" | "trash", from: "inbox" | "archive" = "inbox") => {
    const failed = (error: Error) => toast({ title: error.message, tone: "danger" });
    const back = () => Promise.all(threads.map((thread) => move.mutateAsync({ id: thread.id, to: from }))).catch(failed);
    const single = one(threads);
    void Promise.all(threads.map((thread) => move.mutateAsync({ id: thread.id, to })))
      .then(() => toast({
        title: single ? t(to === "archive" ? "mail.archived" : "mail.deleted", { subject: single }) : t(to === "archive" ? "mail.archivedMany" : "mail.deletedMany", { count: threads.length }),
        action: { label: t("mail.undo"), run: () => void back() },
      }))
      .catch(failed);
  };
}

/** Into a folder, with Undo that puts each back in the folder it came from. */
export function useFileWithUndo() {
  const setCategory = useSetCategory();
  const toast = useToast();
  return (threads: readonly Dragged[], folder: string) => {
    const failed = (error: Error) => toast({ title: error.message, tone: "danger" });
    const moving = threads.filter((thread) => thread.category !== folder);
    if (!moving.length) return;
    const back = () => Promise.all(moving.map((thread) => setCategory.mutateAsync({ id: thread.id, category: thread.category ?? null, undo: true, source: thread.category_source ?? null, why: thread.why ?? null }))).catch(failed);
    const single = one(moving);
    void Promise.all(moving.map((thread) => setCategory.mutateAsync({ id: thread.id, category: folder })))
      .then(() => toast({
        title: single ? t("mail.filed.one", { subject: single, folder }) : t("mail.filed.many", { count: moving.length, folder }),
        action: { label: t("mail.undo"), run: () => void back() },
      }))
      .catch(failed);
  };
}

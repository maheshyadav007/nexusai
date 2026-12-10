"use client";

import type { DragEvent } from "react";
import { useMoveThread, useSetCategory } from "@/ui/client/mail";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";

/** Conversations being dragged: the row, or every ticked row when a ticked one is picked up. */
export interface Dragged {
  id: number;
  subject: string;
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

/** Starts the drag with a small label of how many go, instead of a picture of the row. */
export function startDrag(event: DragEvent, items: readonly Dragged[]) {
  event.dataTransfer.setData(THREADS, JSON.stringify(items));
  event.dataTransfer.effectAllowed = "move";
  const label = document.createElement("div");
  label.textContent = items.length === 1 ? t("mail.drag.one") : t("mail.drag.many", { count: items.length });
  label.className = "fixed -left-full top-0 rounded-md bg-surface-inverse px-3 py-1 text-sm text-ink-inverse";
  document.body.append(label);
  event.dataTransfer.setDragImage(label, 0, 0);
  setTimeout(() => label.remove());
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

"use client";

import { useEffect, useRef } from "react";
import type { MatterRow, Reminder, SaveReminder, SaveTask, Task } from "@/ui/client/contracts.generated";
import { useMatterDismiss, useMatterDone, useMatterReopen, useMatterUndismiss, useReminders, useRemoveReminder, useRemoveTask, useSaveReminder, useSaveTask, useTasks } from "@/ui/client/work";
import { Button } from "@/ui/primitives/Button";
import { Kbd } from "@/ui/primitives/Kbd";
import { useToast } from "@/ui/primitives/Toast";
import { t, tn } from "@/ui/strings";
import { typing } from "@/ui/features/assistant/Shortcuts";

const asTask = (task: Task, proposed: boolean): SaveTask => ({ id: task.id, title: task.title, notes: task.notes, status: task.status, due: task.due ?? null, thread: task.thread ?? null, proposed });
const asReminder = (reminder: Reminder, proposed: boolean): SaveReminder => ({
  id: reminder.id, title: reminder.title, when: reminder.when, repeat: reminder.repeat, thread: reminder.thread ?? null, task: reminder.task ?? null, proposed,
  every_minutes: reminder.every_minutes ?? null, days: reminder.days ?? null, window_start: reminder.window_start ?? null, window_end: reminder.window_end ?? null, until: reminder.until ?? null,
});
const fresh = <T extends { id?: number | null }>(saved: T): T => ({ ...saved, id: null });

/** What Posty suggests on a matter, kept or turned down all at once, each with Undo. The
 * Suggested block's foot and the K key use the same (2026-12-14). */
function useSuggestions(matter: MatterRow, onNext: () => void) {
  const toast = useToast();
  const tasks = useTasks(false);
  const reminders = useReminders();
  const saveTask = useSaveTask();
  const removeTask = useRemoveTask();
  const saveReminder = useSaveReminder();
  const removeReminder = useRemoveReminder();
  const pending = (matter.work ?? []).filter((item) => item.proposed);
  const pendingTasks = pending.flatMap((item) => (item.kind === "task" ? (tasks.data?.tasks ?? []).filter((row) => row.id === item.id) : []));
  const pendingReminders = pending.flatMap((item) => (item.kind === "reminder" ? (reminders.data?.reminders ?? []).filter((row) => row.id === item.id) : []));
  const ready = pendingTasks.length + pendingReminders.length === pending.length;
  const busy = saveTask.isPending || removeTask.isPending || saveReminder.isPending || removeReminder.isPending;

  const keep = async () => {
    const keptTasks = [...pendingTasks];
    const keptReminders = [...pendingReminders];
    await Promise.all([...keptTasks.map((task) => saveTask.mutateAsync(asTask(task, false))), ...keptReminders.map((reminder) => saveReminder.mutateAsync(asReminder(reminder, false)))]);
    toast({
      title: tn("matters.decide.kept", pending.length, { title: matter.title }),
      action: { label: t("matters.decide.undo"), run: () => void Promise.all([...keptTasks.map((task) => saveTask.mutateAsync(asTask(task, true))), ...keptReminders.map((reminder) => saveReminder.mutateAsync(asReminder(reminder, true)))]) },
    });
    onNext();
  };

  // Turn every suggestion down; the matter stays open. Undo brings them back.
  const declineAll = async () => {
    const goneTasks = pendingTasks.map((task) => asTask(task, true));
    const goneReminders = pendingReminders.map((reminder) => asReminder(reminder, true));
    await Promise.all([...pendingTasks.map((task) => removeTask.mutateAsync(task.id)), ...pendingReminders.map((reminder) => removeReminder.mutateAsync(reminder.id))]);
    toast({
      title: tn("matters.decide.declined", goneTasks.length + goneReminders.length),
      action: { label: t("matters.decide.undo"), run: () => void Promise.all([...goneTasks.map((task) => saveTask.mutateAsync(fresh(task))), ...goneReminders.map((reminder) => saveReminder.mutateAsync(fresh(reminder)))]) },
    });
    onNext();
  };
  return { toast, pending, pendingTasks, pendingReminders, ready, busy, keep, declineAll, saveTask, removeTask, saveReminder, removeReminder };
}

/** The foot of the Suggested block: Dismiss all and Keep all, while anything waits. */
export function SuggestedFoot({ matter, onNext }: { matter: MatterRow; onNext: () => void }) {
  const { pending, ready, busy, keep, declineAll } = useSuggestions(matter, onNext);
  if (pending.length < 2) return null;
  return (
    <div className="flex items-center justify-end gap-2 border-t border-line-subtle bg-surface-page px-3 py-2">
      <Button variant="quiet" disabled={!ready || busy} onClick={() => void declineAll()}>{t("matters.decide.dismissAll")}</Button>
      <Button disabled={!ready || busy} onClick={() => void keep()}>
        {t("matters.decide.keepAll")} <Kbd>{t("matters.decide.keepAll.key")}</Kbd>
      </Button>
    </div>
  );
}

/** At the bottom of a matter, where Skip and Done sit on the Sort screen (2026-11-29): the ways
 * through it,
 * each then on to the next matter, with Undo. Keep all (K) keeps what Posty suggests from its
 * mail; Done (D) closes it, interested and finished; Dismiss (X) closes it as not for you, kept
 * apart from done so the agents can learn the difference (2026-11-29). */
export function DecisionBar({ matter, position, onNext }: { matter: MatterRow; position: string; onNext: () => void }) {
  const { toast, pending, pendingTasks, pendingReminders, ready, busy: deciding, keep, saveTask, removeTask, saveReminder, removeReminder } = useSuggestions(matter, onNext);
  const dismiss = useMatterDismiss();
  const undismiss = useMatterUndismiss();
  const finish = useMatterDone();
  const reopen = useMatterReopen();
  const busy = deciding || dismiss.isPending || finish.isPending;

  // Dismiss: not for you. Its suggestions go and the matter closes, kept apart from done. Undo
  // puts both back.
  const notForMe = async () => {
    const goneTasks = pendingTasks.map((task) => asTask(task, true));
    const goneReminders = pendingReminders.map((reminder) => asReminder(reminder, true));
    await Promise.all([...pendingTasks.map((task) => removeTask.mutateAsync(task.id)), ...pendingReminders.map((reminder) => removeReminder.mutateAsync(reminder.id))]);
    await dismiss.mutateAsync(matter.id);
    toast({
      title: t("matters.decide.dismissed", { title: matter.title }),
      action: {
        label: t("matters.decide.undo"),
        run: () => void Promise.all([undismiss.mutateAsync(matter.id), ...goneTasks.map((task) => saveTask.mutateAsync(fresh(task))), ...goneReminders.map((reminder) => saveReminder.mutateAsync(fresh(reminder)))]),
      },
    });
    onNext();
  };

  // Done: interested, and finished. Undo opens it again as it was.
  const done = async () => {
    await finish.mutateAsync(matter.id);
    toast({ title: t("matters.decide.done", { title: matter.title }), action: { label: t("matters.decide.undo"), run: () => reopen.mutate(matter.id) } });
    onNext();
  };

  // K, D and X act on the open matter; the latest choice is read when the key comes.
  const act = useRef({ keep, notForMe, done, can: false, suggestions: false });
  act.current = { keep, notForMe, done, can: ready && !busy, suggestions: pending.length > 0 };
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey || typing(event.target) || !act.current.can) return;
      const key = event.key.toLowerCase();
      const run = key === "k" && act.current.suggestions ? act.current.keep : key === "x" ? act.current.notForMe : key === "d" ? act.current.done : null;
      if (!run) return;
      event.preventDefault();
      void run();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div data-testid="decision-bar" className="flex items-center gap-2 border-t border-line-subtle px-4 py-3">
      {/* All at the left: the right end is where the Ask pill floats (2026-12-14). */}
      <Button variant="quiet" disabled={!ready || busy} onClick={() => void notForMe()}>
        {t("matters.decide.notForMe")} <Kbd>{t("matters.decide.notForMe.key")}</Kbd>
      </Button>
      <Button variant="primary" data-testid="matter-done" disabled={!ready || busy} onClick={() => void done()}>
        {t("matters.decide.doneButton")} <Kbd>{t("matters.decide.done.key")}</Kbd>
      </Button>
      <p className="ml-2 min-w-0 text-sm tabular-nums text-ink-muted">{position}</p>
    </div>
  );
}

/** A done matter's bar, in the same place: where it is in the list, and Reopen. */
export function DoneBar({ matter, position }: { matter: MatterRow; position: string }) {
  const reopen = useMatterReopen();
  return (
    <div data-testid="decision-bar" className="flex items-center gap-2 border-t border-line-subtle px-4 py-3">
      <Button onClick={() => reopen.mutate(matter.id)} loading={reopen.isPending}>{t("matters.reopen")}</Button>
      <p className="ml-2 min-w-0 text-sm tabular-nums text-ink-muted">{position}</p>
    </div>
  );
}

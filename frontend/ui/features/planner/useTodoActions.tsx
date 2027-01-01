"use client";

import { useRouter } from "next/navigation";
import type { SaveTodo, Task, TodoPin } from "@/ui/client/contracts.generated";
import { addDays, dayOf, movedTo, pinOf, whenOf, type Todo } from "@/ui/client/todos";
import { useFinishTodo, usePinTodos, useRemoveReminder, useRemoveTask, useSaveTask, useSaveTodo, useSnooze } from "@/ui/client/work";
import { isSetUp, useHandTask, useRestoreTask } from "@/ui/client/tasks";
import { useLeadName } from "@/ui/client/home";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { useOpenSource } from "@/ui/features/sources/context";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import { useDayWord } from "./words";

export type PinTarget = { room: number; name: string } | { person: string; name: string };

/** What a to-do holds, to make it again when a removal is undone. */
const whole = (todo: Todo): SaveTodo => {
  const { row, title, notes } = todo;
  return { title, notes, ...whenOf(todo), proposed: todo.proposed, thread: row.thread, asked_by: row.asked_by ?? "", room: row.room ?? null, room_message: row.room_message ?? null, prepared_in: row.prepared_in ?? null, ...(todo.kind === "task" ? { source_message: (row as Task).source_message ?? null } : {}) };
};

/** What can be done with a to-do, the same from its circle, its menu and a drop on a day. Whatever
 *  can be taken back says so with Undo. */
export function useTodoActions({ now, pins, onOpen }: { now: string; pins: readonly TodoPin[]; onOpen: (todo: Todo) => void }) {
  const today = now.slice(0, 10);
  const router = useRouter();
  const preview = useOpenSource();
  const assistant = useAssistant();
  const toast = useToast();
  const dayWord = useDayWord(today);
  const finish = useFinishTodo();
  const save = useSaveTodo();
  const snooze = useSnooze();
  const saveTask = useSaveTask();
  const removeTask = useRemoveTask();
  const removeReminder = useRemoveReminder();
  const pinTodos = usePinTodos();
  const hand = useHandTask();
  const restore = useRestoreTask();
  const lead = useLeadName();

  const failed = { onError: (error: Error) => toast({ title: error.message, tone: "danger" as const }) };
  const said = (title: string, undo: () => void) => ({ ...failed, onSuccess: () => toast({ title, action: { label: t("todo.undo"), run: undo } }) });
  const of = ({ kind, id }: Todo) => ({ kind, id });

  const done = (todo: Todo, on = true, putBack: () => void = () => {}) => {
    // The time it's shown with, so ticking it here and by Posty at once doesn't skip a day.
    const input = { ...of(todo), ...(todo.kind === "reminder" ? { when: `${todo.day}T${todo.time}` } : {}) };
    const undone = { onError: (error: Error) => { putBack(); failed.onError(error); } };
    if (on) finish.mutate({ ...input, done: true }, { ...said(t("todo.said.done"), () => finish.mutate({ ...input, done: false }, failed)), ...undone });
    else finish.mutate({ ...input, done: false }, undone);
  };
  const move = (todo: Todo, day: string | null) => {
    if (day === todo.day) return;
    const to = movedTo(day, todo.time, now);
    const before = whenOf(todo);
    save.mutate({ ...of(todo), ...to }, { ...failed, onSuccess: (now) => toast({ title: day ? t("todo.said.moved", { day: dayWord(day, true) }) : t("todo.said.undated"), action: { label: t("todo.undo"), run: () => save.mutate({ kind: now.kind, id: now.id, ...before }, failed) } }) });
  };
  const later = (todo: Todo) => {
    const before = whenOf(todo);
    snooze.mutate({ id: todo.id, minutes: 60 }, said(t("todo.said.hour"), () => save.mutate({ ...of(todo), ...before }, failed)));
  };
  const take = (todo: Todo) => (todo.kind === "task" ? removeTask : removeReminder).mutateAsync(todo.id);
  const together = (work: Promise<unknown>[], { onSuccess, onError }: ReturnType<typeof said>) => void Promise.all(work).then(onSuccess, onError);
  // A task comes back with its steps, people and messages; a reminder is made again.
  const putBack = (todo: Todo) => (todo.kind === "task" ? restore.mutate(todo.id, failed) : save.mutate(whole(todo), failed));
  // The same suggestion from several mails is one row: kept once, dismissed together.
  const keep = (todo: Todo, twins: readonly Todo[] = []) => together([save.mutateAsync({ ...of(todo), proposed: false }), ...twins.map(take)], said(t("todo.said.kept"), () => { save.mutate({ ...of(todo), proposed: true }, failed); twins.forEach(putBack); }));
  const remove = (todo: Todo, twins: readonly Todo[] = []) => together([todo, ...twins].map(take), said(t("todo.said.removed"), () => [todo, ...twins].forEach(putBack)));
  const setPin = (target: PinTarget, pin: TodoPin | undefined) => {
    const who = "room" in target ? { room: target.room } : { person: target.person };
    // Pinning shows by itself, and a message would cover the Day and Pinned switch it brings.
    if (!pin) return pinTodos.mutate({ ...who, pinned: true }, failed);
    pinTodos.mutate({ ...who, pinned: false }, said(t("todo.said.unpinned", { name: target.name }), () => pinTodos.mutate({ ...who, pinned: true, created: pin.created }, failed)));
  };
  const openSource = ({ row }: Todo) => {
    if (row.room && row.room_name) router.push(`/messages?room=${row.room}${row.room_message ? `&message=${row.room_message}` : ""}`);
    else if (row.source_ref) preview.open(row.source_ref);
  };
  const openNotes = ({ row }: Todo) => router.push(`/messages?room=${row.room}&turn=${row.prepared_in}`);
  // With its steps set, it only changes hands. Without, Posty works out in a chat what it needs.
  const doIt = (todo: Todo) => {
    const { row } = todo;
    if (isSetUp(row) && row.done_when) hand.mutate({ id: todo.id, to: "posty" }, said(t("todo.said.handed", { name: lead }), () => hand.mutate({ id: todo.id, to: "me" }, failed)));
    else assistant.start({ context: [`${todo.kind}:${todo.id}`], handOver: `${todo.kind}:${todo.id}`, title: todo.title, text: t("tasks.doIt.prompt") });
  };
  const mine = (todo: Todo) => hand.mutate({ id: todo.id, to: "me" }, said(t("todo.said.mine"), () => hand.mutate({ id: todo.id, to: "posty" }, failed)));

  /** Pinning a room or a person, for the right-click on their name. */
  const pinItem = (target: PinTarget): MenuItem => {
    const pin = pins.find((one) => ("room" in target ? one.room === target.room : one.room === null && one.person === target.person.trim().replace(/\s+/g, " ").toLowerCase()));
    return { id: "room" in target ? "pin-room" : "pin-person", label: t(pin ? "todo.unpin" : "todo.pin", { name: target.name }), icon: pin ? "roomUnpin" : "roomPin", onSelect: () => setPin(target, pin) };
  };
  const pinItems = ({ row }: Todo): MenuItem[] => [
    ...(row.room && row.room_name ? [pinItem({ room: row.room, name: row.room_name })] : []),
    ...(row.asked_by ? [pinItem({ person: row.asked_by, name: row.asked_by })] : []),
  ];

  const items = (todo: Todo, twins: readonly Todo[] = []): MenuItem[] => {
    const { row } = todo;
    const inRoom = Boolean(row.room && row.room_name);
    const show: MenuItem[] = inRoom || row.source_ref ? [{ id: "show", label: t(inRoom ? "todo.menu.showRoom" : "todo.menu.showMail"), icon: inRoom ? "roomGroup" : "fromEmail", onSelect: () => openSource(todo) }] : [];
    const gone = (label: string): MenuItem => ({ id: "remove", label, icon: "trash", danger: true, divider: true, onSelect: () => remove(todo, twins) });
    if (todo.proposed) return [{ id: "keep", label: t("todo.menu.keep"), icon: "check", onSelect: () => keep(todo, twins) }, ...show, gone(t("todo.menu.dismiss"))];
    if (todo.completed) return [{ id: "undone", label: t("todo.menu.undone"), icon: "retry", onSelect: () => done(todo, false) }, ...show, gone(t("todo.menu.remove"))];
    // Posty's progress is on its steps, so only one the person does is marked as in progress.
    const byPosty = todo.kind === "task" && (row as Task).done_by === "posty";
    const status = todo.kind === "task" && !byPosty ? (row as Task).status : null;
    const days = ([["today", today], ["tomorrow", addDays(today, 1)], ["week", addDays(today, 7 - ((new Date(`${today}T12:00`).getDay() + 6) % 7))], ["none", null]] as const).filter(([, day]) => day !== todo.day && !(day === null && todo.repeats));
    return [
      { id: "done", label: t("todo.menu.done"), icon: "check", onSelect: () => done(todo) },
      { id: "move", label: t("todo.menu.move"), icon: "date", items: [...(todo.kind === "reminder" ? [{ id: "hour", label: t("todo.day.hour"), onSelect: () => later(todo) }] : []), ...days.map(([key, day]) => ({ id: key, label: t(`todo.day.${key}`), onSelect: () => move(todo, day) })), { id: "other", label: t("todo.day.other"), divider: true, onSelect: () => onOpen(todo) }] },
      ...(status ? [{ id: "progress", label: t("todo.menu.progress"), icon: "play" as const, checked: status === "in_progress", onSelect: () => { const task = row as Task; saveTask.mutate({ id: task.id, title: task.title, notes: task.notes, due: task.due, thread: task.thread, proposed: false, status: status === "in_progress" ? "todo" : "in_progress" }, failed); } }] : []),
      byPosty ? { id: "mine", label: t("todo.menu.mine"), icon: "person", onSelect: () => mine(todo) } : { id: "doIt", label: t("todo.menu.doIt"), icon: "agent", onSelect: () => doIt(todo) },
      ...show,
      ...pinItems(todo).map((item, index) => (index ? item : { ...item, divider: true })),
      gone(t("todo.menu.remove")),
    ];
  };
  return { today, items, pinItem, pinItems, done, move, keep, remove, openSource, openNotes, doIt, mine, pinned: (todo: Todo) => Boolean(pinOf(todo, pins)), doneDay: (todo: Todo) => (todo.completed && dayOf(todo.completed) !== today ? dayWord(dayOf(todo.completed)) : "") };
}

export type TodoActions = ReturnType<typeof useTodoActions>;

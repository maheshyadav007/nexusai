"use client";

import { useEffect, useRef, useState } from "react";
import { useWhen } from "@/ui/client/format";
import type { TodoPin } from "@/ui/client/contracts.generated";
import { useLeadName } from "@/ui/client/home";
import { whenOf, type Todo, type When } from "@/ui/client/todos";
import { isSetUp } from "@/ui/client/tasks";
import { useSaveTodo } from "@/ui/client/work";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { RoundCheck, SuggestedCheck } from "@/ui/primitives/Checkbox";
import { Dialog } from "@/ui/primitives/Dialog";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Field, FieldRows } from "@/ui/primitives/Field";
import { BareTextarea, Pressable } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";
import { sourceOf } from "./source";
import { TaskFacts, TaskFoot, TaskGoal, TaskResult, TaskSteps } from "./TaskParts";
import { useTodoActions, type TodoActions } from "./useTodoActions";
import { WhenPicker, WhenWords } from "./WhenPicker";
import { WhoPicker, whoWords, type Who } from "./WhoPicker";

/** Everything about it, each part edited where it stands. A day or a time is saved once its picker
 *  closes, since a time turns a task into a reminder and back. */
function Details({ todo, now, actions, onMoved, onClose }: { todo: Todo; now: string; actions: TodoActions; onMoved: (key: string) => void; onClose: () => void }) {
  const save = useSaveTodo();
  const lead = useLeadName();
  const said = useWhen();
  const { row } = todo;
  const kept = whenOf(todo);
  const [draft, setDraft] = useState<When | null>(null);
  const [picking, setPicking] = useState(false);
  const when = draft ?? kept;
  const commit = () => {
    if (!draft) return;
    const changed = Object.fromEntries(Object.entries(draft).filter(([name, value]) => JSON.stringify(value) !== JSON.stringify(kept[name as keyof When])));
    if (!Object.keys(changed).length) return setDraft(null);
    save.mutate({ kind: todo.kind, id: todo.id, ...changed }, { onSuccess: (made) => onMoved(`${made.kind}-${made.id}`), onSettled: () => setDraft(null) });
  };
  const who: Who = { person: row.asked_by ?? "", room: row.room && row.room_name ? { id: row.room, name: row.room_name } : null };
  const [choosing, setChoosing] = useState(false);
  const setWho = (next: Who) => save.mutate({ kind: todo.kind, id: todo.id, ...(next.person === who.person ? {} : { asked_by: next.person }), ...(next.room?.id === who.room?.id ? {} : { room: next.room?.id ?? null }) });
  const from = sourceOf(todo, "day");
  // One with steps opens as they are: what it needs, how far it is and what waits for the person.
  const task = isSetUp(row) ? row : null;
  const day = (
    <Field label={t(task ? "task.by" : "todo.when")}>{() => (
      <WhenPicker value={when} now={now} open={picking} onOpenChange={(next) => { setPicking(next); if (!next) commit(); }} onChange={setDraft} trigger={<Button variant="quiet" className="-ml-3 w-fit max-w-full flex-wrap font-normal text-ink-primary"><span className="sr-only">{t("todo.when")}</span><WhenWords when={when} today={now.slice(0, 10)} /></Button>} />
    )}</Field>
  );
  const suggestion = todo.proposed ? (
    <>
      <Button variant={task ? "secondary" : "primary"} onClick={() => actions.keep(todo)}>{t("todo.menu.keep")}</Button>
      <Button variant="quiet" onClick={() => { actions.remove(todo); onClose(); }}>{t("todo.menu.dismiss")}</Button>
    </>
  ) : null;
  const closed = Boolean(todo.completed);
  return (
    <div className="flex flex-col gap-5 pl-6">
      {task && closed ? <TaskResult task={task} /> : task ? <TaskGoal task={task} /> : null}
      {row.asked_text ? (
        <blockquote className="flex max-w-content flex-col gap-2">
          <p className="whitespace-pre-line font-serif text-lg text-ink-primary">{row.asked_text}</p>
          {from ? <Pressable onClick={() => { onClose(); actions.openSource(todo); }} className="flex w-fit max-w-full items-center gap-2 rounded-sm text-md text-ink-muted transition-colors duration-fast hover:text-ink-primary"><Icon name={from.icon} className="h-4 w-4 shrink-0" /><span className="truncate">{t(from.icon === "roomGroup" ? "todo.menu.showRoom" : "todo.menu.showMail")}{row.asked_at ? `, ${said(row.asked_at)}` : ""}</span></Pressable> : null}
        </blockquote>
      ) : null}
      <FieldRows>
        {task && !closed ? <TaskFacts task={task} due={day} /> : task ? null : day}
        {!task || (whoWords(who) && !closed) ? <Field label={t("todo.askedBy")}>{() => (
          <WhoPicker value={who} open={choosing} onOpenChange={setChoosing} onChange={setWho} trigger={<Button variant="quiet" className={`-ml-3 w-fit max-w-full font-normal ${whoWords(who) ? "text-ink-primary" : "text-ink-muted"}`}><span className="sr-only">{t("todo.askedBy")}</span><span className="truncate">{whoWords(who) || t("todo.nobody")}</span></Button>} />
        )}</Field> : null}
        {!task || (todo.notes && !closed) ? <Field label={t("todo.notes")}>{({ id }) => <Notes id={id} todo={todo} onSave={(notes) => save.mutate({ kind: todo.kind, id: todo.id, notes })} />}</Field> : null}
      </FieldRows>
      {task ? <TaskSteps task={task} live /> : null}
      {task ? <TaskFoot task={task}>{suggestion}</TaskFoot> : (
        <div className="flex items-center gap-2">
          {suggestion ?? <Button variant="ai" onClick={() => { onClose(); actions.doIt(todo); }}>{t("todo.menu.doIt")}</Button>}
          {row.prepared_in && row.room_name ? <Button variant="quiet" onClick={() => { onClose(); actions.openNotes(todo); }}>{t("tasks.prepared", { name: lead })}</Button> : null}
        </div>
      )}
      {save.isError ? <ErrorState title={t("planner.saveFailed")} description={save.error.message} /> : null}
    </div>
  );
}

function Notes({ id, todo, onSave }: { id: string; todo: Todo; onSave: (notes: string) => void }) {
  const [notes, setNotes] = useState(todo.notes);
  useEffect(() => setNotes(todo.notes), [todo.notes]);
  return <div className="flex min-h-control items-center"><BareTextarea id={id} rows={1} value={notes} maxLength={20000} placeholder={t("todo.note.placeholder")} onChange={(event) => setNotes(event.target.value)} onBlur={() => { if (notes !== todo.notes) onSave(notes); }} className="w-full rounded-sm py-1 text-md outline-none" /></div>;
}

function Title({ todo, onClose }: { todo: Todo; onClose: () => void }) {
  const save = useSaveTodo();
  const [title, setTitle] = useState(todo.title);
  const field = useRef<HTMLTextAreaElement>(null);
  useEffect(() => setTitle(todo.title), [todo.title]);
  useEffect(() => field.current?.focus({ preventScroll: true }), []);
  const keep = () => {
    if (!title.trim()) setTitle(todo.title);
    else if (title.trim() !== todo.title) save.mutate({ kind: todo.kind, id: todo.id, title: title.trim() });
  };
  return <BareTextarea rows={1} ref={field} aria-label={t("todo.title")} value={title} maxLength={500} onChange={(event) => setTitle(event.target.value)} onBlur={keep} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); keep(); onClose(); } }} className="w-full pt-1 text-lg font-medium outline-none" />;
}

/** A to-do, opened over the page it was on, so the list under it doesn't move (2026-12-25). */
function TodoDialog({ todo, now, actions, onMoved, onClose }: { todo: Todo | undefined; now: string; actions: TodoActions; onMoved: (key: string) => void; onClose: () => void }) {
  // The last one stays while the dialog closes, and while a new time turns a task into a reminder.
  const [last, setLast] = useState(todo);
  if (todo && todo !== last) setLast(todo);
  const shown = todo ?? last;
  if (!shown) return null;
  const check = shown.proposed ? <SuggestedCheck label={t("todo.keep.name", { title: shown.title })} onAccept={() => actions.keep(shown)} />
    : <RoundCheck label={t("todo.check", { title: shown.title })} checked={Boolean(shown.completed)} onChange={(on) => { actions.done(shown, on); if (on) onClose(); }} />;
  return (
    <Dialog title={shown.title} shape={isSetUp(shown.row) ? "anchored" : "dialog"} open={todo !== undefined} onOpenChange={(open) => { if (!open) onClose(); }} heading={<div className="flex min-h-control items-start gap-4"><span className="flex h-control shrink-0 items-center">{check}</span><Title todo={shown} onClose={onClose} /></div>}>
      <Details key={shown.key} todo={shown} now={now} actions={actions} onMoved={onMoved} onClose={onClose} />
    </Dialog>
  );
}

/** What can be done with to-dos on a page, and the dialog one opens in: the same on To do and Today. */
export function useTodoDialog({ todos, now, pins }: { todos: readonly Todo[]; now: string; pins: readonly TodoPin[] }) {
  const [open, setOpen] = useState<string | null>(null);
  const actions = useTodoActions({ now, pins, onOpen: (todo) => setOpen(todo.key) });
  const dialog = <TodoDialog todo={todos.find((todo) => todo.key === open)} now={now} actions={actions} onMoved={setOpen} onClose={() => setOpen(null)} />;
  return { actions, dialog, open: (todo: Todo) => setOpen(todo.key) };
}

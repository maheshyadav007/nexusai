"use client";

import { useEffect, useRef, useState } from "react";
import { useWhen } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { isLate, waitedDays, whenOf, type Todo, type When } from "@/ui/client/todos";
import { useSaveTodo } from "@/ui/client/work";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { RoundCheck, SuggestedCheck } from "@/ui/primitives/Checkbox";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Field, FieldRows } from "@/ui/primitives/Field";
import { ListRow } from "@/ui/primitives/List";
import { Reveal } from "@/ui/primitives/Motion";
import { BareInput, BareTextarea, Pressable } from "@/ui/primitives/Pressable";
import { SMOOTH } from "@/ui/primitives/motionValues";
import { t } from "@/ui/strings";
import type { TodoActions } from "./useTodoActions";
import { WhenPicker, WhenWords } from "./WhenPicker";
import { WhoPicker, whoWords, type Who } from "./WhoPicker";
import { useWhenWord } from "./words";

export const TODO_DRAG = "application/x-nexusai-todo";
const UNFOLDED = SMOOTH.duration * 1000;
export type Under = "day" | "room" | "person" | "done";

/** Where it's from: the person and the room, or the mail. Under a pinned room the room is already
 *  said, and under a pinned person the person is. */
function sourceOf({ row }: Todo, under: Under) {
  const room = row.room && row.room_name ? row.room_name : "";
  const person = row.asked_by ?? "";
  if (under === "room") return person ? ({ icon: "person", words: person } as const) : null;
  if (under === "person") return room ? ({ icon: "roomGroup", words: room } as const) : row.source_ref ? ({ icon: "fromEmail", words: t("todo.mail") } as const) : null;
  if (room) return { icon: "roomGroup", words: whoWords({ person, room: { id: 0, name: room } }) } as const;
  if (row.source_ref) return { icon: "fromEmail", words: person || t("todo.mail") } as const;
  return person ? ({ icon: "person", words: person } as const) : null;
}

/** One quiet phrase, the first that applies. */
function usePhrase(todo: Todo, now: number): string {
  const lead = useLeadName();
  const { row } = todo;
  if (todo.completed || todo.proposed) return "";
  if (row.looks_done) return t("todo.looksDone");
  if (row.prepared_in && row.room_name) return t("todo.notesReady", { name: lead });
  if ("status" in row && row.status === "in_progress") return t("todo.inProgress");
  const waited = waitedDays(todo, now);
  return waited ? t("todo.waiting", { count: waited }) : "";
}

/** Everything about it, each part edited where it stands. A day or a time is saved once its picker
 *  closes, since a time turns a task into a reminder and back. */
function Details({ todo, now, actions, onMoved }: { todo: Todo; now: string; actions: TodoActions; onMoved: (key: string) => void }) {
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
  return (
    <div className="ml-3 flex flex-col gap-4 pb-3 pl-6 pr-2 pt-2">
      {row.asked_text ? (
        <blockquote className="flex max-w-content flex-col gap-2">
          <p className="whitespace-pre-line font-serif text-lg text-ink-primary">{row.asked_text}</p>
          {from ? <Pressable onClick={() => actions.openSource(todo)} className="flex w-fit max-w-full items-center gap-2 rounded-sm text-md text-ink-muted transition-colors duration-fast hover:text-ink-primary"><Icon name={from.icon} className="h-4 w-4 shrink-0" /><span className="truncate">{t(from.icon === "roomGroup" ? "todo.menu.showRoom" : "todo.menu.showMail")}{row.asked_at ? `, ${said(row.asked_at)}` : ""}</span></Pressable> : null}
        </blockquote>
      ) : null}
      <FieldRows>
        <Field label={t("todo.when")}>{() => (
          <WhenPicker value={when} now={now} open={picking} onOpenChange={(next) => { setPicking(next); if (!next) commit(); }} onChange={setDraft} trigger={<Button variant="quiet" className="-ml-3 w-fit max-w-full flex-wrap font-normal text-ink-primary"><span className="sr-only">{t("todo.when")}</span><WhenWords when={when} today={now.slice(0, 10)} /></Button>} />
        )}</Field>
        <Field label={t("todo.askedBy")}>{() => (
          <WhoPicker value={who} open={choosing} onOpenChange={setChoosing} onChange={setWho} trigger={<Button variant="quiet" className={`-ml-3 w-fit max-w-full font-normal ${whoWords(who) ? "text-ink-primary" : "text-ink-muted"}`}><span className="sr-only">{t("todo.askedBy")}</span><span className="truncate">{whoWords(who) || t("todo.nobody")}</span></Button>} />
        )}</Field>
        <Field label={t("todo.notes")}>{({ id }) => <Notes id={id} todo={todo} onSave={(notes) => save.mutate({ kind: todo.kind, id: todo.id, notes })} />}</Field>
      </FieldRows>
      <div className="flex items-center gap-2">
        <Button variant="ai" onClick={() => actions.doIt(todo)}>{t("todo.menu.doIt")}</Button>
        {row.prepared_in && row.room_name ? <Button variant="quiet" onClick={() => actions.openNotes(todo)}>{t("tasks.prepared", { name: lead })}</Button> : null}
      </div>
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
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => setTitle(todo.title), [todo.title]);
  useEffect(() => field.current?.focus({ preventScroll: true }), []);
  const keep = () => {
    if (!title.trim()) setTitle(todo.title);
    else if (title.trim() !== todo.title) save.mutate({ kind: todo.kind, id: todo.id, title: title.trim() });
  };
  return <BareInput ref={field} aria-label={t("todo.title")} value={title} maxLength={500} onChange={(event) => setTitle(event.target.value)} onBlur={keep} onKeyDown={(event) => { if (event.key === "Enter") { keep(); onClose(); } }} className="w-full truncate text-md outline-none" />;
}

/** One to-do: its circle, its name, one quiet phrase, where it's from and when. A click opens it
 *  in place, right-click has what can be done with it, and it can be dropped on a day. */
export function TodoRow({ todo, under, moment, now, next = false, open, onOpen, actions }: { todo: Todo; under: Under; moment: number; now: string; next?: boolean; open: boolean; onOpen: (key: string | null) => void; actions: TodoActions }) {
  const whenWord = useWhenWord(now.slice(0, 10));
  const phrase = usePhrase(todo, moment);
  const row = useRef<HTMLLIElement>(null);
  // Shown ticked for as long as the save takes, so the click answers at once.
  const [ticked, setTicked] = useState(false);
  useEffect(() => setTicked(false), [todo]);
  // Opened near the bottom, it's brought up once it has unfolded.
  useEffect(() => {
    if (!open) return;
    const settled = setTimeout(() => row.current?.scrollIntoView({ block: "nearest" }), UNFOLDED);
    return () => clearTimeout(settled);
  }, [open]);
  const from = sourceOf(todo, under);
  const late = isLate(todo, now);
  const done = Boolean(todo.completed);
  const pinned = under === "day" && actions.pinned(todo);
  const word = under === "done" ? actions.doneDay(todo) : whenWord(todo, under !== "day");
  const close = () => {
    onOpen(null);
    requestAnimationFrame(() => row.current?.querySelector("[data-title-words]")?.closest("button")?.focus());
  };
  const pins = actions.pinItems(todo);
  const source = from ? (
    <Pressable onClick={() => actions.openSource(todo)} className="flex min-w-0 items-center gap-3 rounded-sm text-md text-ink-muted transition-colors duration-fast hover:text-ink-primary" title={from.words}>
      <Icon name={pinned ? "roomPin" : from.icon} className="h-4 w-4 shrink-0" />
      <span className="truncate">{from.words}</span>
    </Pressable>
  ) : null;
  return (
    <ContextMenu items={actions.items(todo)}>
      <ListRow
        ref={row}
        plain
        testid="todo"
        {...(open ? { state: "open" } : {})}
        draggable={!open && !done && !todo.proposed}
        onDragStart={(event) => { event.dataTransfer.setData(TODO_DRAG, todo.key); event.dataTransfer.effectAllowed = "move"; }}
        onKeyDown={(event) => { if (event.key === "Escape" && open && row.current?.contains(event.target as Node)) close(); }}
        lead={todo.proposed ? <SuggestedCheck label={t("todo.keep.name", { title: todo.title })} onAccept={() => actions.keep(todo)} /> : <RoundCheck label={t("todo.check", { title: todo.title })} checked={done || ticked} onChange={(on) => { setTicked(on); actions.done(todo, on); }} />}
        {...(open ? { onClick: (event) => { if (row.current?.contains(event.target as Node) && !(event.target as Element).closest("button, input, textarea, a, label, [data-details]")) close(); } } : { onOpen: () => onOpen(todo.key) })}
        title={open ? <Title todo={todo} onClose={close} /> : <><span data-title-words className={done ? "text-ink-muted line-through" : ""}>{todo.title}</span>{phrase ? <span className="ml-3 text-ink-muted">{phrase}</span> : null}</>}
        trailing={open ? null : (
          <span className="flex items-center gap-3">
            <span className="hidden w-field md:flex">{source && pins.length ? <ContextMenu items={pins}>{source}</ContextMenu> : source}</span>
            <span className={`flex w-guide items-center justify-end gap-2 whitespace-nowrap text-md tabular-nums ${late ? "font-medium text-status-warning" : next ? "font-medium text-time-now" : "text-ink-muted"}`}>
              {todo.repeats && under !== "done" ? <Icon name="repeat" className="h-4 w-4 shrink-0 text-ink-muted" /> : null}
              {word}
            </span>
          </span>
        )}
        below={<Reveal open={open}><div data-details><Details todo={todo} now={now} actions={actions} onMoved={onOpen} /></div></Reveal>}
      />
    </ContextMenu>
  );
}

"use client";

import { useEffect, useState } from "react";
import type { Task } from "@/ui/client/contracts.generated";
import { useWhen } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { isLate, waitedDays, type Todo } from "@/ui/client/todos";
import { Icon } from "@/ui/icons";
import { RoundCheck, SuggestedCheck } from "@/ui/primitives/Checkbox";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { ListRow } from "@/ui/primitives/List";
import { Pressable } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";
import { sourceOf, type Under } from "./source";
import type { TodoActions } from "./useTodoActions";
import { useWhenWord } from "./words";

export const TODO_DRAG = "application/x-nexusai-todo";

/** One quiet phrase, the first that applies. */
function usePhrase(todo: Todo, now: number): string {
  const lead = useLeadName();
  const when = useWhen();
  const { row } = todo;
  if (todo.completed || todo.proposed) return "";
  if (todo.kind === "task") {
    const { done_by, ready, needs, waiting, start_at } = row as Task;
    if (done_by === "posty") return start_at && (row as Task).started ? t("task.starts.when", { when: when(start_at) }) : ready ? t("todo.ready", { count: ready }) : needs ? t("todo.needsYou") : waiting ? t("todo.waitingFor", { count: waiting }) : t("todo.on", { name: lead });
  }
  if (row.looks_done) return t("todo.looksDone");
  if (row.prepared_in && row.room_name) return t("todo.notesReady", { name: lead });
  if ("status" in row && row.status === "in_progress") return t("todo.inProgress");
  const waited = waitedDays(todo, now);
  return waited ? t("todo.waiting", { count: waited }) : "";
}

/** One to-do: its circle, its name, one quiet phrase, where it's from and when. A click opens it,
 *  right-click has what can be done with it, and it can be dropped on a day. A suggestion found in
 *  several mails is one row, with its `twins`. */
export function TodoRow({ todo, twins = [], under, moment, now, next = false, onOpen, actions }: { todo: Todo; twins?: readonly Todo[]; under: Under; moment: number; now: string; next?: boolean; onOpen: (todo: Todo) => void; actions: TodoActions }) {
  const whenWord = useWhenWord(now.slice(0, 10));
  const phrase = usePhrase(todo, moment);
  const asks = todo.kind === "task" && (todo.row as Task).stage === "waiting_you";
  // Shown ticked for as long as the save takes, so the click answers at once.
  const [ticked, setTicked] = useState<boolean | null>(null);
  useEffect(() => setTicked(null), [todo]);
  const from = sourceOf(todo, under);
  const late = isLate(todo, now) && !todo.proposed;
  const done = Boolean(todo.completed);
  const pinned = under === "day" && actions.pinned(todo);
  const word = done ? actions.doneDay(todo) : whenWord(todo, under !== "day");
  const pins = actions.pinItems(todo);
  const words = twins.length ? t("todo.mails", { count: twins.length + 1 }) : from?.words;
  const source = from ? (
    <Pressable onClick={() => actions.openSource(todo)} className="flex min-w-0 items-center gap-3 rounded-sm text-md text-ink-muted transition-colors duration-fast hover:text-ink-primary" title={words}>
      <Icon name={pinned ? "roomPin" : from.icon} className="h-4 w-4 shrink-0" />
      <span className="truncate">{words}</span>
    </Pressable>
  ) : null;
  return (
    <ContextMenu items={actions.items(todo, twins)}>
      <ListRow
        plain
        testid="todo"
        leadWidth="tick"
        draggable={!done}
        onDragStart={(event) => { event.dataTransfer.setData(TODO_DRAG, todo.key); event.dataTransfer.effectAllowed = "move"; }}
        lead={todo.proposed ? <SuggestedCheck label={t("todo.keep.name", { title: todo.title })} onAccept={() => actions.keep(todo, twins)} /> : <RoundCheck label={t("todo.check", { title: todo.title })} checked={ticked ?? done} onChange={(on) => { setTicked(on); actions.done(todo, on, () => setTicked(null)); }} />}
        onOpen={() => onOpen(todo)}
        title={<span className="flex"><span className={`truncate ${done ? "text-ink-muted line-through" : ""}`}>{todo.title}</span>{phrase ? <span className={`ml-3 shrink-0 ${asks ? "font-medium text-status-danger" : "text-ink-muted"}`}>{phrase}</span> : null}</span>}
        trailing={
          <span className="flex items-center gap-3">
            <span className="hidden w-field md:flex">{source && pins.length ? <ContextMenu items={pins}>{source}</ContextMenu> : source}</span>
            <span className={`flex w-guide items-center justify-end gap-2 whitespace-nowrap text-md tabular-nums ${late ? "font-medium text-status-warning" : next ? "font-medium text-time-now" : "text-ink-muted"}`}>
              {todo.repeats && !done ? <Icon name="repeat" className="h-4 w-4 shrink-0 text-ink-muted" /> : null}
              {word}
            </span>
          </span>
        }
      />
    </ContextMenu>
  );
}

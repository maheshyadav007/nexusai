"use client";

import { useEffect, useState } from "react";
import type { Task } from "@/ui/client/contracts.generated";
import { useDateOnly, useRelativeTime, useShortDate } from "@/ui/client/format";
import { AddBar, DuePicker } from "./AddBar";
import { useRemoveTask, useSaveTask, useTasks } from "@/ui/client/work";
import { AskAgent } from "@/ui/features/agent/AskAgent";
import { RoundCheck, SuggestedCheck } from "@/ui/primitives/Checkbox";
import { Button } from "@/ui/primitives/Button";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { DoneGroup, DoneRow } from "@/ui/primitives/DoneGroup";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { ExpandRow } from "@/ui/primitives/ExpandRow";
import { Field } from "@/ui/primitives/Field";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input, Textarea } from "@/ui/primitives/Input";
import { Presence, Rise } from "@/ui/primitives/Motion";
import { ListGroup, MetaDot } from "@/ui/primitives/List";
import { Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Popover } from "@/ui/primitives/Popover";
import { Segmented } from "@/ui/primitives/Segmented";
import { Select } from "@/ui/primitives/Select";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t, tn, type StringKey } from "@/ui/strings";
import { AskedByField, originBits, PreparedButton } from "./Origin";

const STATUSES = [
  { value: "todo", label: t("tasks.status.todo") },
  { value: "in_progress", label: t("tasks.status.inProgress") },
  { value: "done", label: t("tasks.status.done") },
];

type View = "open" | "suggested";

const fields = (task: Task) => ({ id: task.id, title: task.title, notes: task.notes, status: task.status, due: task.due ?? null, thread: task.thread ?? null, proposed: task.proposed });

const today = () => new Date().toLocaleDateString("sv-SE");
const inDays = (days: number) => { const date = new Date(); date.setDate(date.getDate() + days); return date.toLocaleDateString("sv-SE"); };

function bucket(task: Task): StringKey {
  if (!task.due) return "tasks.group.noDate";
  if (task.due < today()) return "tasks.group.overdue";
  if (task.due === today()) return "tasks.group.today";
  if (task.due <= inDays(7)) return "tasks.group.week";
  return "tasks.group.later";
}
const ORDER: readonly StringKey[] = ["tasks.group.overdue", "tasks.group.today", "tasks.group.week", "tasks.group.later", "tasks.group.noDate"];

function Check({ task, onChange }: { task: Task; onChange: (done: boolean) => void }) {
  const done = task.status === "done";
  return <RoundCheck label={task.title} checked={done} onChange={onChange} />;
}

function TaskRow({ task }: { task: Task }) {
  const save = useSaveTask();
  const remove = useRemoveTask();
  const formatDay = useDateOnly();
  const relative = useRelativeTime();
  const [title, setTitle] = useState(task.title);
  const [notes, setNotes] = useState(task.notes);
  useEffect(() => setTitle(task.title), [task.title]);
  useEffect(() => setNotes(task.notes), [task.notes]);
  const overdue = task.status !== "done" && task.due !== null && task.due !== undefined && task.due < today();
  const update = (changes: Partial<ReturnType<typeof fields>> & { asked_by?: string }) => save.mutate({ ...fields(task), ...changes });
  const done = task.status === "done";
  return (
    <Rise as="li" settle="position">
      <ContextMenu items={[{ id: "done", label: t(done ? "menu.markOpen" : "menu.markDone"), onSelect: () => update({ status: done ? "todo" : "done" }) }, { id: "remove", label: t("menu.remove"), icon: "trash", danger: true, onSelect: () => remove.mutate(task.id) }]}>
      {/* A suggestion wears the AI's edge until it's accepted, here and everywhere it shows. */}
      <div className={task.proposed ? "ai-edge rounded-lg" : ""} data-suggested={task.proposed || undefined}>
      <ExpandRow
        variant="list"
        testid="task"
        label={t("tasks.details", { title: task.title })}
        leading={task.proposed ? <SuggestedCheck round label={t("tasks.suggested.check")} /> : <Check task={task} onChange={(next) => update({ status: next ? "done" : "todo" })} />}
        title={<span className={done ? "text-ink-muted line-through" : ""}>{task.title}</span>}
        meta={
          <span className="flex min-w-0 items-center gap-2">
            {[
              ...originBits(task),
              task.looks_done ? <span key="looks" className="font-medium text-status-success">{t("today.looksDone")}</span> : null,
              task.notes ? <span key="notes" className="min-w-0 truncate">{task.notes.split("\n")[0]}</span> : null,
            ].filter(Boolean).flatMap((item, index) => (index ? [<MetaDot key={`dot-${index}`} />, item] : [item]))}
          </span>
        }
        aside={
          <>
            {/* Under Today the heading already says the day. */}
            {task.due && (task.proposed || task.due !== today()) ? <span className={`shrink-0 text-sm tabular-nums ${overdue ? "font-medium text-status-danger" : "text-ink-muted"}`}>{formatDay(task.due)}</span> : null}
            {task.proposed ? <span className="flex shrink-0 items-center gap-1">
              <Button variant="quiet" onClick={() => remove.mutate(task.id)}>
                {t("tasks.dismiss")}
              </Button>
              <Button variant="primary" onClick={() => update({ proposed: false })}>
                {t("tasks.keep")}
              </Button>
            </span> : null}
          </>
        }
      >
        <div className="grid gap-3 md:grid-cols-3">
          <div className="md:col-span-3">
            <Field label={t("tasks.title")}>{({ invalid, ...control }) => <Input invalid={invalid} value={title} onChange={(event) => setTitle(event.target.value)} onBlur={() => title.trim() && title !== task.title && update({ title: title.trim() })} {...control} />}</Field>
          </div>
          <AskedByField value={task.asked_by ?? ""} onSave={(asked_by) => update({ asked_by })} />
          <Field label={t("tasks.due")}>{({ invalid, ...control }) => <Input className="py-1" type="date" invalid={invalid} value={task.due ?? ""} onChange={(event) => update({ due: event.target.value || null })} {...control} />}</Field>
          <Field label={t("tasks.statusLabel")}>{({ id }) => <Select id={id} value={task.status} options={STATUSES} onChange={(status) => update({ status: status as Task["status"] })} />}</Field>
          <div className="md:col-span-3">
            <Field label={t("tasks.notes")}>{({ invalid, ...control }) => <Textarea invalid={invalid} rows={2} value={notes} onChange={(event) => setNotes(event.target.value)} onBlur={() => notes !== task.notes && update({ notes })} {...control} />}</Field>
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p data-testid="task-times" className="text-sm tabular-nums text-ink-muted">
            {t(task.source === "agent" ? "tasks.addedByAgent" : "tasks.added", { when: relative(task.created) })}
            {task.updated && task.updated !== task.created ? ` · ${t("tasks.changed", { when: relative(task.updated) })}` : ""}
            {task.completed ? ` · ${t("tasks.finished", { when: relative(task.completed) })}` : ""}
          </p>
          <div className="flex items-center gap-1">
            <PreparedButton item={task} />
            <AskAgent context={[`task:${task.id}`]} title={task.title} label={t("tasks.doIt")} text={t("tasks.doIt.prompt")} quiet={false} />
            <IconButton icon="trash" label={t("tasks.remove", { title: task.title })} onClick={() => remove.mutate(task.id)} />
          </div>
        </div>
        {save.isError || remove.isError ? <ErrorState title={t("planner.saveFailed")} description={save.error?.message ?? remove.error?.message ?? ""} /> : null}
      </ExpandRow>
      </div>
      </ContextMenu>
    </Rise>
  );
}

const ANY = "any";
/** Where a task came from, as the filter names it: a room, mail, or nowhere. */
const place = (task: Task) => (task.room && task.room_name ? `room:${task.room}` : task.source_ref ? "mail" : "");

/** Each value once, by name, under one that means any. */
function choices(any: string, found: readonly (readonly [value: string, label: string])[]) {
  return [{ value: ANY, label: any }, ...[...new Map(found.filter(([value]) => value))].map(([value, label]) => ({ value, label })).sort((a, b) => a.label.localeCompare(b.label))];
}

export function TasksScreen() {
  const tasks = useTasks(true);
  const save = useSaveTask();
  const [view, setView] = useState<View>("open");
  const [title, setTitle] = useState("");
  const [due, setDue] = useState<string | null>(null);
  const [where, setWhere] = useState(ANY);
  const [asker, setAsker] = useState(ANY);
  const every = tasks.data?.tasks ?? [];
  const all = every.filter((task) => (where === ANY || place(task) === where) && (asker === ANY || task.asked_by === asker));
  const filtered = where !== ANY || asker !== ANY;
  const clear = () => { setWhere(ANY); setAsker(ANY); };
  const suggested = all.filter((task) => task.proposed);
  const open = all.filter((task) => !task.proposed && task.status !== "done");
  const done = all.filter((task) => task.status === "done");
  const overdue = open.filter((task) => bucket(task) === "tasks.group.overdue").length;
  const shown = view === "open" ? open : suggested;
  const day = useShortDate();
  const add = () => save.mutate({ title: title.trim(), ...(due ? { due } : {}) }, { onSuccess: () => { setTitle(""); setDue(null); } });
  const groups = view === "open" ? ORDER.map((key) => ({ key, rows: shown.filter((task) => bucket(task) === key) })).filter((group) => group.rows.length) : [{ key: null, rows: shown }];
  return (
    <Page label={t("nav.tasks")}>
      <PageHeader
        title={t("nav.tasks")}
        summary={tasks.data ? [tn("tasks.summary", open.length), overdue ? t("tasks.overdueCount", { count: overdue }) : null].filter(Boolean).join(" · ") : undefined}
        action={<><Segmented hideLabel label={t("tasks.show")} value={view} onChange={setView} options={[
          { value: "open", label: t("tasks.view.open", { count: open.length }) },
          { value: "suggested", label: t("tasks.view.suggested", { count: suggested.length }) },
        ]} />
        <Popover label={t("tasks.filter")} trigger={<IconButton icon="filter" label={t("tasks.filter")} className={filtered ? "bg-selected text-ink-primary" : ""} />}>
          <div className="flex flex-col gap-3">
            <Field label={t("tasks.filter.where")}>{({ id }) => <Select id={id} value={where} onChange={setWhere} options={choices(t("tasks.filter.anywhere"), every.map((task) => [place(task), task.room_name ?? t("nav.mail")]))} />}</Field>
            <Field label={t("tasks.askedBy")}>{({ id }) => <Select id={id} value={asker} onChange={setAsker} options={choices(t("tasks.filter.anyone"), every.map((task) => [task.asked_by ?? "", task.asked_by ?? ""]))} />}</Field>
            {filtered ? <div className="flex justify-end"><Button variant="quiet" onClick={clear}>{t("tasks.filter.clear")}</Button></div> : null}
          </div>
        </Popover></>}
      />
      <AddBar label={t("tasks.new")} placeholder={t("tasks.new.placeholder")} icon="add" value={title} onChange={setTitle} onSubmit={add} pending={save.isPending} ready={Boolean(title.trim())} picker={<DuePicker value={due} onChange={setDue} />} />
      {save.isError ? <ErrorState title={t("planner.saveFailed")} description={save.error.message} /> : null}
      {tasks.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {tasks.isError ? <ErrorState title={t("tasks.error")} onRetry={() => void tasks.refetch()} /> : null}
      {tasks.isSuccess && shown.length === 0 && filtered ? <EmptyState icon="filter" title={t("tasks.empty.filtered")} action={<Button onClick={clear}>{t("tasks.filter.clearAll")}</Button>} /> : null}
      {tasks.isSuccess && shown.length === 0 && !filtered ? <EmptyState done={view === "open"} icon="tasks" title={t(view === "open" ? "tasks.empty" : "tasks.empty.suggested")} /> : null}
      <Presence>
        {groups.map((group) => (
          <Rise key={group.key ?? "all"} settle="position">
            {group.key ? (
              <ListGroup title={t(group.key)} detail={String(group.rows.length)} {...(group.key === "tasks.group.overdue" ? { tone: "danger" as const } : {})}>
                <Presence>{group.rows.map((task) => <TaskRow key={task.id} task={task} />)}</Presence>
              </ListGroup>
            ) : (
              // The tab already names them and counts them.
              <ul aria-label={t("tasks.suggestions")} className="flex flex-col gap-2">
                <Presence>{group.rows.map((task) => <TaskRow key={task.id} task={task} />)}</Presence>
              </ul>
            )}
          </Rise>
        ))}
      </Presence>
      {view === "open" ? (
        <DoneGroup label={t("done.label")} count={done.length} testid="tasks-done">
          {done.map((task) => <DoneRow key={task.id} testid="task-done" title={task.title} meta={[task.completed ? day(task.completed) : null, task.looks_done || null].filter(Boolean).join(" · ")} action={<Button variant="quiet" onClick={() => save.mutate({ ...fields(task), status: "todo" })}>{t("menu.markOpen")}</Button>} />)}
        </DoneGroup>
      ) : null}
    </Page>
  );
}

"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { copyText } from "@/ui/client/browser";
import type { Task, TaskMessage, WorkStep } from "@/ui/client/contracts.generated";
import { useRunTime, useWhen } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { currentStep, goalWords, messagesOf, names, nextIs, owing, quietOnes, useChangeMessage, useChangeStep, useDontSend, useHandTask, usePlanTask, useSendMessages, useStartTask, waitsForSend, yesStep } from "@/ui/client/tasks";
import { useMatter, useSessionLines } from "@/ui/client/work";
import { useAssistantIfAny } from "@/ui/features/assistant/AssistantProvider";
import { Markdown } from "@/ui/features/assistant/Markdown";
import { useWaitingChats } from "@/ui/features/assistant/Work";
import { useOpenSource } from "@/ui/features/sources/context";
import { documentSource } from "@/ui/features/sources/kinds";
import { Button } from "@/ui/primitives/Button";
import { ChatCardActions, chatCard } from "@/ui/primitives/ChatCard";
import { StepMark } from "@/ui/primitives/Checkbox";
import { StateMark } from "@/ui/primitives/StateMark";
import { Step, Steps } from "@/ui/primitives/Steps";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { Field } from "@/ui/primitives/Field";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { BareInput, BareTextarea, Pressable } from "@/ui/primitives/Pressable";
import { Select } from "@/ui/primitives/Select";
import { LiveDot } from "@/ui/primitives/LiveDot";
import { useToast } from "@/ui/primitives/Toast";
import { t, tn } from "@/ui/strings";

// The parts of a task with steps, the same in its card in a chat and where it opens on Tasks
// (HAND_IT_OVER_PLAN, B5). Only what's filled in shows.

function useFailed() {
  const toast = useToast();
  return { onError: (error: Error) => toast({ title: error.message, tone: "danger" as const }) };
}

/** What has to be true for it to be done. */
export function TaskGoal({ task }: { task: Task }) {
  return task.done_when ? <p data-testid="task-goal" className="max-w-content font-serif text-lg text-ink-primary">{t("task.doneWhen", { what: goalWords(task.done_when) })}</p> : null;
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return <Field label={label}>{() => <div className="flex min-h-control flex-col justify-center py-1 text-md text-ink-primary">{children}</div>}</Field>;
}

/** Who and what it needs, and what Posty does by itself. Goes inside FieldRows. */
export function TaskFacts({ task, due }: { task: Task; due: ReactNode }) {
  const lead = useLeadName();
  const plan = usePlanTask();
  const hand = useHandTask();
  const failed = useFailed();
  const when = useWhen();
  const source = useOpenSource();
  const matter = useMatter(task.matter ?? null).data?.matter;
  const people = task.people ?? [];
  const files = task.files ?? [];
  const mine = task.done_by !== "posty";
  // Once it's the person's again, nothing wakes Posty and nothing goes out.
  const posty = !mine || !task.started;
  const answers = owing(task);
  const next = nextIs(task);
  const wakes = posty ? [
    ...(answers.length ? [t("task.wakes.answer", { who: names(answers, "disjunction") })] : []),
    ...(task.steps ?? []).filter((step) => step.state !== "done" && step.waits_text).map((step) => step.waits_text as string),
    ...(next && task.nudge_at ? [t(next === "remind" ? "task.wakes.remind" : "task.wakes.tell", { when: when(task.nudge_at) })] : []),
  ] : [];
  return (
    <>
      {people.length ? (
        <Fact label={t("task.people")}>
          <p>{people.map((person, index) => <span key={person.id}>{index ? ", " : ""}{person.name} <span className="text-ink-muted">{person.room_name ? t("task.people.room", { room: person.room_name }) : person.address ? <span title={person.address}>{t("task.people.mail")}</span> : null}</span></span>)}</p>
        </Fact>
      ) : null}
      {files.length ? (
        <Fact label={t("task.files")}>
          {files.map((file) => <Pressable key={file.id} onClick={() => source.open(documentSource(file.key))} className="w-fit max-w-full truncate rounded-sm text-left underline-offset-2 hover:underline">{file.name}</Pressable>)}
        </Fact>
      ) : null}
      {matter ? <Fact label={t("task.matter")}><p className="truncate">{matter.title}</p></Fact> : null}
      {task.start_at ? <Fact label={t("task.starts")}><p data-testid="task-starts">{when(task.start_at)}</p></Fact> : null}
      {due}
      {wakes.length ? <Fact label={t("task.wakes")}>{wakes.map((line) => <p key={line}>{line}</p>)}</Fact> : null}
      {posty && people.length ? (
        <Field label={t("task.sending")}>{({ id }) => (
          <Select line id={id} value={task.sending ?? "ask"} onChange={(sending) => plan.mutate({ id: task.id, sending: sending as NonNullable<Task["sending"]> }, failed)} options={(["ask", "auto", "prepare"] as const).map((value) => ({ value, label: t(`task.sending.${value}`) }))} />
        )}</Field>
      ) : null}
      {task.started ? (
        <Field label={t("task.doneBy")}>{({ id }) => (
          <Select line id={id} value={task.done_by ?? "me"} onChange={(to) => hand.mutate({ id: task.id, to: to as "me" | "posty" }, failed)} options={[{ value: "posty", label: lead }, { value: "me", label: t("task.doneBy.me") }]} />
        )}</Field>
      ) : null}
    </>
  );
}

const STATE: Readonly<Record<TaskMessage["state"], { key: "task.message.ready" | "task.message.held" | "task.message.failed" | "task.message.sending" | "task.message.sent"; tone: string }>> = {
  ready: { key: "task.message.ready", tone: "text-status-danger" },
  held: { key: "task.message.held", tone: "text-status-warning" },
  failed: { key: "task.message.failed", tone: "text-status-danger" },
  sending: { key: "task.message.sending", tone: "text-ink-muted" },
  sent: { key: "task.message.sent", tone: "text-ink-muted" },
  dropped: { key: "task.message.held", tone: "text-ink-muted" },
};

/** The words of a message, changed where they stand and saved as the box is left. */
function MessageWords({ message, focus }: { message: TaskMessage; focus: boolean }) {
  const change = useChangeMessage();
  const failed = useFailed();
  const [subject, setSubject] = useState(message.subject ?? "");
  const [text, setText] = useState(message.text);
  const box = useRef<HTMLTextAreaElement>(null);
  useEffect(() => setSubject(message.subject ?? ""), [message.subject]);
  useEffect(() => setText(message.text), [message.text]);
  useEffect(() => { if (focus) box.current?.focus({ preventScroll: true }); }, [focus]);
  const keep = () => {
    if (!text.trim()) return setText(message.text);
    if (text !== message.text || subject !== (message.subject ?? "")) change.mutate({ id: message.id, text, ...(message.kind === "mail" ? { subject } : {}) }, failed);
  };
  return (
    <>
      {message.kind === "mail" ? <BareInput aria-label={t("mail.subject")} value={subject} maxLength={1000} onChange={(event) => setSubject(event.target.value)} onBlur={keep} className="w-full rounded-sm text-md font-medium outline-none" /> : null}
      <BareTextarea ref={box} rows={1} aria-label={t("task.message.text", { to: message.to_name })} value={text} onChange={(event) => setText(event.target.value)} onBlur={keep} className="w-full rounded-sm text-md outline-none" />
    </>
  );
}

/** A message waiting for Send, as a chat shows it on its own: who it's to, what it says, and Send. */
export function PreparedMessageCard({ message }: { message: TaskMessage }) {
  const send = useSendMessages();
  const drop = useDontSend();
  const failed = useFailed();
  const waits = waitsForSend(message);
  const items: MenuItem[] = waits ? [{ id: "copy", label: t("menu.copy"), onSelect: () => void copyText(message.text) }, { id: "drop", label: t("task.message.dontSend"), onSelect: () => drop.mutate(message.id, failed) }] : [];
  return (
    <ContextMenu items={items}>
      <section data-testid="prepared-message" data-state={message.state} aria-label={t("task.message.to", { to: message.to_name })} className={chatCard()}>
        <p className="text-md text-ink-muted" title={(message.to ?? []).join(", ")}>{t("task.message.to", { to: message.to_name })}{message.cc?.length ? `, ${message.cc.join(", ")}` : ""}</p>
        {message.subject && !(waits && message.kind === "mail") ? <p className="text-md font-medium text-ink-primary">{message.subject}</p> : null}
        {waits ? <div className="flex flex-col gap-2"><MessageWords message={message} focus={false} /></div> : <p className="whitespace-pre-line text-md text-ink-primary">{message.text}</p>}
        {waits && message.note ? <p className="whitespace-pre-line text-sm text-status-warning">{message.note}</p> : null}
        {waits ? (
          <ChatCardActions>
            <Button variant="primary" loading={send.isPending} onClick={() => send.mutate([message.id], failed)}>{t("chat.mail.send")}</Button>
            <Button disabled={send.isPending} onClick={() => drop.mutate(message.id, failed)}>{t("task.message.dontSend")}</Button>
          </ChatCardActions>
        ) : <p className="text-md text-ink-muted">{t(message.state === "dropped" ? "chat.mail.notSent" : STATE[message.state].key)}</p>}
      </section>
    </ContextMenu>
  );
}

function StepMessage({ message, first, alone }: { message: TaskMessage; first: boolean; alone: boolean }) {
  const [open, setOpen] = useState(false);
  const send = useSendMessages();
  const drop = useDontSend();
  const failed = useFailed();
  const waits = waitsForSend(message);
  const state = STATE[message.state];
  const items: MenuItem[] = waits ? [
    { id: "edit", label: t("task.message.edit"), takesFocus: true, onSelect: () => setOpen(true) },
    ...(alone ? [] : [{ id: "send", label: t("task.message.sendOne"), onSelect: () => send.mutate([message.id], failed) }]),
    { id: "drop", label: t("task.message.dontSend"), divider: true, onSelect: () => drop.mutate(message.id, failed) },
  ] : [];
  // Escape closes the message, not the task it's in.
  return (
    <ContextMenu items={items}>
      <li data-testid="task-message" data-state={message.state} title={open ? undefined : t("task.message.to", { to: message.to_name })} onKeyDown={(event) => { if (open && event.key === "Escape") { event.stopPropagation(); setOpen(false); } }} className="flex items-start gap-4 rounded-sm text-md data-[state=open]:bg-hover">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          {open && waits ? (
            <>
              <p className="text-ink-muted" title={(message.to ?? []).join(", ")}>{t("task.message.to", { to: message.to_name })}</p>
              <MessageWords message={message} focus />
            </>
          ) : (
            <Pressable aria-expanded={open} onClick={() => setOpen(!open)} className={`w-full min-w-0 rounded-sm text-left text-ink-secondary transition-colors duration-fast hover:text-ink-primary ${open ? "whitespace-pre-line" : first ? "line-clamp-2" : "truncate"}`}>{open ? message.text : message.text.replace(/\s+/g, " ")}</Pressable>
          )}
          {waits && message.note ? <p className="whitespace-pre-line text-sm text-ink-muted">{message.note}</p> : null}
        </div>
        <span className={`shrink-0 ${state.tone}`}>{t(state.key)}</span>
      </li>
    </ContextMenu>
  );
}

function StepRow({ task, step, current, live, bare, sendable, onAdd }: { task: Task; step: WorkStep; current: boolean; live: boolean; bare: boolean; sendable: number; onAdd: () => void }) {
  const change = useChangeStep();
  const failed = useFailed();
  const at = useRunTime();
  const [editing, setEditing] = useState<"text" | "result" | null>(null);
  const done = step.state === "done";
  const messages = messagesOf(task, step);
  const save = (value: string) => {
    const now = value.trim();
    const kind = editing;
    setEditing(null);
    if (!kind || !now || now === step[kind]) return;
    change.mutate({ task: task.id, id: step.id, ...(kind === "text" ? { text: now } : { result: now, done: true }) }, failed);
  };
  const items: MenuItem[] = live ? [
    { id: "edit", label: t("task.step.edit"), takesFocus: true, onSelect: () => setEditing("text") },
    { id: "result", label: t(step.result ? "task.step.changeResult" : "task.step.result"), takesFocus: true, onSelect: () => setEditing("result") },
    { id: "add", label: t("task.step.add"), takesFocus: true, onSelect: onAdd },
    { id: "remove", label: t("todo.menu.remove"), danger: true, divider: true, onSelect: () => change.mutate({ task: task.id, id: step.id, remove: true }, failed) },
  ] : [];
  const field = editing ? <StepField key={editing} label={t(editing === "text" ? "task.step.edit" : "task.step.result")} value={step[editing] ?? ""} {...(editing === "result" ? { most: 2000 } : {})} onSave={save} onCancel={() => setEditing(null)} /> : null;
  // Turning while Posty is at it, half full while it waits for the person's yes, a dot while it waits for someone else; otherwise it can be ticked.
  const mark = current && (task.stage === "working" || task.needs) ? <StateMark state={task.needs ? "asks" : "working"} />
    : <StepMark label={t("todo.check", { title: step.text })} state={done ? "done" : current && task.started ? "current" : "open"} {...(live ? { onChange: (on: boolean) => change.mutate({ task: task.id, id: step.id, done: on }, failed) } : {})} />;
  return (
    <Step card={!live && !bare} mark={mark} state={done ? "done" : current ? "current" : "open"} items={items} text={editing === "text" ? field : step.text} result={editing === "result" ? field : step.result} time={done && step.at ? <time dateTime={step.at}>{at(step.at)}</time> : null}>
      {messages.length ? <ul className="flex flex-col gap-2 pl-6">{messages.map((message, index) => <StepMessage key={message.id} message={message} first={index === 0} alone={sendable < 2} />)}</ul> : null}
    </Step>
  );
}

function StepField({ label, value, most = 300, onSave, onCancel }: { label: string; value: string; most?: number; onSave: (value: string) => void; onCancel: () => void }) {
  const [text, setText] = useState(value);
  const field = useRef<HTMLInputElement>(null);
  const left = useRef(false);
  useEffect(() => field.current?.focus({ preventScroll: true }), []);
  const end = (run: () => void) => { if (left.current) return; left.current = true; run(); };
  return <BareInput ref={field} aria-label={label} placeholder={label} value={text} maxLength={most} onChange={(event) => setText(event.target.value)} onBlur={() => end(() => onSave(text))} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); end(() => onSave(text)); } if (event.key === "Escape") { event.stopPropagation(); end(onCancel); } }} className="w-full rounded-sm text-md outline-none" />;
}

/** The steps with their count, each with the messages written for it. `live` when they can be ticked,
 *  `bare` where the count is already shown. */
export function TaskSteps({ task, live, bare = false }: { task: Task; live: boolean; bare?: boolean }) {
  const steps = task.steps ?? [];
  const current = currentStep(task);
  const done = steps.filter((step) => step.state === "done").length;
  const change = useChangeStep();
  const failed = useFailed();
  const [adding, setAdding] = useState(false);
  const add = (text: string) => { setAdding(false); if (text.trim()) change.mutate({ task: task.id, text: text.trim() }, failed); };
  const sendable = (task.messages ?? []).filter(waitsForSend).length;
  return (
    <section aria-label={t("task.steps")} className={`flex flex-col gap-2 ${bare ? "" : "border-t border-line-subtle pt-3"}`}>
      {bare ? null : <header className="flex min-h-control items-center justify-between text-md">
        <h3 className="font-medium text-ink-primary">{t("task.steps")}</h3>
        <span data-testid="step-count" className="tabular-nums text-ink-muted">{task.started || done ? t("task.steps.count", { done, count: steps.length }) : steps.length}</span>
      </header>}
      <Steps>{steps.map((step) => <StepRow key={step.id} task={task} step={step} current={step.id === current?.id} live={live} sendable={sendable} bare={bare} onAdd={() => setAdding(true)} />)}</Steps>
      {adding ? <div className="flex min-h-control items-center gap-3"><StepMark label="" state="open" /><StepField label={t("task.step.add")} value="" onSave={add} onCancel={() => setAdding(false)} /></div> : null}
    </section>
  );
}

/** What came of it, first once it's done, or that it left nothing to read. */
export function TaskResult({ task }: { task: Task }) {
  // As it came back to the chat it's from, with what it cites.
  const back = useSessionLines(task.set_up_in ?? "").data?.lines.findLast((line) => line.work === "task" && line.ref === task.id && line.kind === "finished");
  if (task.result) return <div data-testid="task-result"><Markdown text={back?.text || task.result} sources={back?.sources ?? []} /></div>;
  return task.started && task.done_by === "posty" ? <p data-testid="task-result" className="text-md text-ink-muted">{t("work.noReport")}</p> : null;
}

/** What the person is asked: their yes to what's above it, an answer, or to let it go on. */
function Needs({ task, here, onOpen }: { task: Task; here: boolean; onOpen: (() => void) | undefined }) {
  const hand = useHandTask();
  const step = useChangeStep();
  const failed = useFailed();
  const router = useRouter();
  const assistant = useAssistantIfAny();
  const waits = useWaitingChats()(task.chat);
  const { chat } = task;
  const yes = yesStep(task);
  const open = onOpen ?? (chat && !here ? () => router.push(`/agent/sessions/${chat}`) : null);
  // What to change is said in its own chat, with its box ready.
  const change = chat && assistant ? () => { open?.(); assistant.fill(chat, ""); } : null;
  return (
    <div role="status" data-testid="task-needs" className="flex flex-col gap-3">
      {/* A yes is asked for by its own step, right above. */}
      {yes ? null : <p className="flex items-center gap-2 text-md font-medium text-agent-waiting"><LiveDot tone="waiting" />{task.needs}</p>}
      <div className="flex items-center gap-2">
        {yes ? <Button variant="primary" loading={step.isPending} onClick={() => step.mutate({ task: task.id, id: yes.id, done: true }, failed)}>{t("task.confirm")}</Button>
          : waits ? (open ? <Button variant="primary" onClick={open}>{t("task.answer")}</Button> : null)
          : <Button loading={hand.isPending} onClick={() => hand.mutate({ id: task.id, to: "posty" }, failed)}>{t("task.goOn")}</Button>}
        {yes && change ? <Button onClick={change}>{t("task.change")}</Button> : null}
        {open && !waits && !(yes && change) ? <Button variant="quiet" onClick={open}>{t("task.openChat")}</Button> : null}
      </div>
    </div>
  );
}

/** Where it is and what comes next, in a few words. */
export function useNext(task: Task): string {
  const when = useWhen();
  if (!task.started || task.done_by !== "posty" || task.status === "done" || task.needs) return "";
  if (task.start_at) return t("task.starts.when", { when: when(task.start_at) });
  if (task.handed) return t("task.next.waiting", { who: task.handed });
  const next = nextIs(task);
  const quiet = quietOnes(task);
  if (next && task.nudge_at) return t(next === "remind" ? "task.next.remind" : "task.next.tell", { when: when(task.nudge_at) });
  const step = currentStep(task);
  if (task.stage === "working") return step?.text ?? "";
  if (quiet.length) return t("task.next.waiting", { who: names(quiet) });
  return step?.waits_text ? t("task.next.until", { what: step.waits_text }) : "";
}

/** Start, or Send and how many, with what comes next beside it. `here` is its own chat, `bare`
 *  under words rather than in a card. */
export function TaskFoot({ task, bare = false, here = false, onOpen, children }: { task: Task; bare?: boolean; here?: boolean; onOpen?: () => void; children?: ReactNode }) {
  const start = useStartTask();
  const send = useSendMessages();
  const failed = useFailed();
  const when = useWhen();
  const next = useNext(task);
  const waiting = (task.messages ?? []).filter(waitsForSend);
  const closed = task.status === "done" || task.status === "stopped";
  const starts = !task.started && !closed;
  // Before its time comes, they go out with its start.
  const sends = !starts && !closed && !task.start_at && waiting.length > 0;
  if (!starts && !sends && !next && !children && !task.needs) return null;
  return (
    <footer className={`flex flex-col gap-4 ${bare ? "" : "border-t border-line-subtle pt-4"}`}>
      {task.needs && !closed && task.done_by === "posty" ? <Needs task={task} here={here} onOpen={onOpen} /> : null}
      {starts || sends || children || next ? (
        <div className="flex flex-wrap items-center gap-3">
          {starts ? <Button variant="primary" loading={start.isPending} onClick={() => start.mutate(task.id, failed)}>{task.start_at ? t("task.start.when", { when: when(task.start_at) }) : waiting.length ? tn("task.startSend", waiting.length) : t("task.start")}</Button> : null}
          {sends ? <Button variant="primary" loading={send.isPending} onClick={() => send.mutate(waiting.map((message) => message.id), failed)}>{t("task.send", { count: waiting.length })}</Button> : null}
          {children}
          {next ? <span data-testid="task-next" className={`${starts || sends || children ? "ml-auto" : ""} text-md text-ink-muted`}>{next}</span> : null}
        </div>
      ) : null}
    </footer>
  );
}

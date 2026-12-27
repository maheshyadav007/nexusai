"use client";

import type { ReactNode } from "react";
import type { SessionLine, Task } from "@/ui/client/contracts.generated";
import { useWhen } from "@/ui/client/format";
import { waitsForSend, yesStep } from "@/ui/client/tasks";
import { useSessionLines, useTasks, useTeamTask, useTeamTasks } from "@/ui/client/work";
import { taskState, workState, type WorkState } from "@/ui/client/workRows";
import { useChatTasks } from "@/ui/features/planner/TaskCards";
import { PreparedMessageCard, TaskFoot, useNext } from "@/ui/features/planner/TaskParts";
import { useTaskMenu } from "@/ui/features/planner/useTaskMenu";
import { Icon } from "@/ui/icons";
import { t } from "@/ui/strings";
import { Markdown } from "./Markdown";
import { saidNotDone, type ToolPart } from "./parts";
import { QuestionBack } from "./Question";
import { stepNow } from "./ThinkingTrace";
import { SessionMessage } from "./SessionMessage";
import { Dots, STATE_WORDS, useAgentCard, useOpenChat, useWorkMenu } from "./Work";

// The one way a session an agent started shows in the chat it was started from: what goes to it and
// whatever comes back, each a message with its title on the arc. The same for Posty's tasks and work
// given to any agent, from one saved record (backend agent/session_lines.py), so a reload shows what
// was there.

const Side = ({ asks = false, children }: { asks?: boolean; children: ReactNode }) => <span className={`flex shrink-0 items-center gap-1 text-sm ${asks ? "text-agent-waiting" : "text-ink-muted"}`}>{children}</span>;
const Tick = () => <><Icon name="check" className="h-3 w-3" /><span className="sr-only">{t("work.finished")}</span></>;

/** Whose session it is. A task of the chat's own agent goes without saying. */
function useWho() {
  const cardOf = useAgentCard();
  return (line: SessionLine) => cardOf(line.agent ?? "")?.name ?? "";
}

function useLineMenu(line: SessionLine, task: Task | undefined) {
  const given = useTeamTasks(false).data?.tasks.find((one) => line.work === "agent" && one.id === line.ref);
  const work = useWorkMenu(given);
  const menu = useTaskMenu();
  return { items: task ? menu(task) : work.items, dialog: work.dialog };
}

interface LineProps { line: SessionLine; task: Task | undefined; onOpen: (() => void) | undefined }

/** Said when it finished with nothing to read. */
const noReport = (line: SessionLine) => (line.kind === "finished" && !line.text ? t("work.noReport") : "");

const asksNow = (line: SessionLine) => line.kind === "asked" && !line.answered;

function WhereTaskIs({ task }: { task: Task }) {
  const next = useNext(task);
  return next && task.stage !== "working" ? <span data-testid="task-next">{next}</span> : null;
}

const stateOf = (line: SessionLine, task: Task | undefined): WorkState | null =>
  task && line.waiting ? "asks" : task ? taskState(task) : line.state ? workState({ state: line.state as Parameters<typeof workState>[0]["state"] }, line.waiting) : null;

/** Whose it is, and where it is while it runs. How it ended is told by what came back, so it's said
 *  here only when nothing did. `where` is what the chat holds after this line about the same work. */
function Standing({ line, task, where }: { line: SessionLine; task: Task | undefined; where: Where }) {
  const who = useWho();
  const agent = line.work === "agent" ? who(line) : "";
  const state = where.sentAgain ? null : stateOf(line, task);
  const latest = useTeamTask(line.work === "agent" && state === "working" ? line.ref : null).data?.steps?.at(-1)?.tool;
  const step = latest ? stepNow(latest) : "";
  const held = state === "working" && Boolean(line.held);
  const working = state === "working" && !held;
  const over = state === "done" || state === "stopped" || state === "notAccepted" || state === "canceled";
  // Closing it as not done is itself a message, and says so.
  const ended = over && (where.cameBack || state === "notAccepted");
  const word = !ended && state && state in STATE_WORDS ? t(STATE_WORDS[state as keyof typeof STATE_WORDS]) : "";
  // What it asks stands where it came back, if it did.
  if (line.waiting && !where.sentAgain && !where.asked) return <Side asks>{t("work.asks", { agent: who(line) })}</Side>;
  return (
    <Side>
      <span>{[working ? agent || t("work.working") : agent, held ? line.held : working ? agent && step : word].filter(Boolean).join(" · ")}</span>
      {working ? <Dots /> : null}
      {state === "done" && !ended ? <Tick /> : null}
      {task && state === "next" ? <WhereTaskIs task={task} /> : null}
    </Side>
  );
}

interface Where { cameBack: boolean; sentAgain: boolean; asked: boolean }
const SENT = new Set<SessionLine["kind"]>(["started", "told"]);
function whereIn(all: readonly SessionLine[], line: SessionLine): Where {
  const later = all.filter((one) => one.id > line.id && one.work === line.work && one.ref === line.ref);
  return { cameBack: later.some((one) => !SENT.has(one.kind)), sentAgain: later.some((one) => SENT.has(one.kind)), asked: later.some(asksNow) };
}

/** It started: what it was given, and the session that has it. */
function Started({ line, task, onOpen, where }: LineProps & { where: Where }) {
  const { items, dialog } = useLineMenu(line, task);
  const state = stateOf(line, task);
  const written = task?.needs ? [] : (task?.messages ?? []).filter(waitsForSend);
  const own = task && task.started && !task.start_at && written.length && state !== "done" && state !== "canceled" ? written : [];
  return (
    <div data-testid="work" data-state={state ?? undefined} className="flex flex-col gap-2">
      {dialog}
      <SessionMessage way="out" name={line.title} text={line.text ?? ""} strong={!where.sentAgain && ((state === "working" && !line.held) || state === "asks" || state === "next")} items={items} onOpen={onOpen} side={<Standing line={line} task={task} where={where} />} />
      {/* What it wrote and may not send by itself. */}
      {own.map((message) => <PreparedMessageCard key={message.id} message={message} />)}
      {task && own.length > 1 ? <TaskFoot task={task} bare /> : null}
    </div>
  );
}

/** What there is to say beside the title of what came back: a plain answer needs only its time. */
function cameBackAs({ kind }: SessionLine, agent: string) {
  if (kind === "asked") return t("work.asks", { agent });
  return kind === "stopped" ? t("work.state.canceled") : kind === "failed" ? t("work.state.stopped") : "";
}

/** Said to it while it works, or to send its work back. */
function Told({ line, task, onOpen, where }: LineProps & { where: Where }) {
  const { items, dialog } = useLineMenu(line, task);
  return (
    <div data-testid="work-told">
      {dialog}
      <SessionMessage way="out" name={line.title} text={line.text ?? ""} side={<Standing line={line} task={task} where={where} />} items={items} onOpen={onOpen} />
    </div>
  );
}

/** Something came back from it. `words` when the chat itself says nothing about it. */
function Back({ line, task, onOpen, words }: LineProps & { words: boolean }) {
  const who = useWho();
  const when = useWhen();
  const { items, dialog } = useLineMenu(line, task);
  const { kind, answered } = line;
  const asks = kind === "asked";
  // Only the last thing a task needs is still open, and it's settled where it's shown.
  const open = line.work === "task" && !line.question && !answered && (asks || kind === "failed") && task?.needs && task.done_by === "posty" ? task : null;
  // The buttons say what's needed, unless they only take a yes to what was found.
  const said = line.question || (open && !yesStep(open)) ? "" : line.text ?? "";
  const whole = said && (asks || kind === "said" || line.work === "task" || words);
  const as = [cameBackAs(line, who(line)), noReport(line)].filter(Boolean).join(" · ");
  return (
    <div data-testid="work-returned" data-kind={kind} className={`flex flex-col ${line.question ? "gap-1" : "gap-3"}`}>
      {dialog}
      <SessionMessage way="in" name={line.title} text={said} items={items} onOpen={onOpen} side={<Side asks={asks && !answered}><span className="tabular-nums">{as ? `${as} · ` : ""}<time dateTime={line.time}>{when(line.time)}</time></span></Side>}>
        {whole ? <div data-testid="work-words"><Markdown text={said} sources={line.sources ?? []} /></div> : null}
      </SessionMessage>
      {line.question ? <QuestionBack id={line.question} session={line.waiting ? line.session ?? null : null} text={line.text ?? ""} answered={line.answered ?? false} answer={line.answer ?? null} /> : null}
      {open ? <TaskFoot task={open} bare {...(onOpen ? { onOpen } : {})} /> : null}
    </div>
  );
}

/** The lines that stand at one place of a chat, in the order they happened. */
export function SessionLines({ lines, chat, full, words = false }: { lines: readonly SessionLine[] | undefined; chat: string; full: boolean; words?: boolean }) {
  const here = useChatTasks(chat);
  // One taken up again in another chat belongs to that one, and still shows here.
  const everywhere = useTasks(true).data?.tasks ?? [];
  const taskOf = (id: number) => here.find((one) => one.id === id) ?? everywhere.find((one) => one.id === id);
  const go = useOpenChat(full);
  const all = useSessionLines(chat).data?.lines;
  if (!lines?.length) return null;
  const onOpen = ({ session }: SessionLine) => (session && go ? () => go(session) : undefined);
  const draw = (line: SessionLine) => {
    const task = line.work === "task" ? taskOf(line.ref) : undefined;
    const where = whereIn(all ?? lines, line);
    if (line.kind === "started") return <Started key={line.id} line={line} task={task} onOpen={onOpen(line)} where={where} />;
    if (line.kind === "told") return <Told key={line.id} line={line} task={task} onOpen={onOpen(line)} where={where} />;
    return <Back key={line.id} line={line} task={task} onOpen={onOpen(line)} words={words} />;
  };
  return <>{lines.map(draw)}</>;
}

/** Work being handed over, until it's saved, or that wasn't. */
export function HandingOver({ part }: { part: ToolPart }) {
  const output = typeof part.output === "string" ? part.output : null;
  const refused = part.state === "output-denied" || part.state === "output-error" || saidNotDone(output);
  const objective = String(part.input?.objective || "");
  const title = String(part.input?.title || objective);
  if (!title && !refused) return null;
  return (
    <div data-testid="work" data-state={refused ? "stopped" : "working"}>
      <SessionMessage way="out" name={title} text={objective} strong={!refused} side={refused ? <span className="shrink-0 text-sm text-status-danger" title={part.errorText ?? output ?? ""}>{t("work.notGiven")}</span> : part.output === undefined ? <Side><Dots /></Side> : null} />
    </div>
  );
}

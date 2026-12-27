"use client";

import type { ReactNode } from "react";
import type { SessionLine, Task } from "@/ui/client/contracts.generated";
import { plainText } from "@/ui/client/plainText";
import { waitsForSend, yesStep } from "@/ui/client/tasks";
import { useSessionLines, useTasks, useTeamTask, useTeamTasks } from "@/ui/client/work";
import { taskState, workState, type WorkState } from "@/ui/client/workRows";
import { useChatTasks } from "@/ui/features/planner/TaskCards";
import { PreparedMessageCard, TaskFoot, useNext } from "@/ui/features/planner/TaskParts";
import { useTaskMenu } from "@/ui/features/planner/useTaskMenu";
import { Icon } from "@/ui/icons";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { StateMark } from "@/ui/primitives/StateMark";
import { t } from "@/ui/strings";
import { Markdown } from "./Markdown";
import { saidNotDone, type ToolPart } from "./parts";
import { groupLines } from "./placeLines";
import { QuestionBack } from "./Question";
import { stepNow } from "./ThinkingTrace";
import { Trigger, TRIGGER_BOX, TriggerWords } from "./Trigger";
import { Curve, Dots, MARK, STATE_WORDS, useAgentCard, useOpenChat, useWorkMenu } from "./Work";

// The one way a session an agent started shows in the chat it was started from: a curve down with
// its title when it starts, and the curve turned round in a box with its title over whatever comes
// back, since that sets the chat's agent going again (Mahesh, 2026-12-27). The same for Posty's tasks and work given to any agent, from one saved
// record (backend agent/session_lines.py), so a reload shows what was there.

const ROW = "flex w-full items-center gap-2 rounded-md py-1 pl-1 text-left";

/** A curve down, a title and a few words, opening the session it's about. */
function Arc({ strong = false, title, items = [], onOpen, children }: { strong?: boolean; title: string; items?: MenuItem[]; onOpen?: (() => void) | undefined; children?: ReactNode }) {
  const body = (
    <>
      <Curve />
      <span className={`min-w-0 truncate text-md ${strong ? "text-ink-primary" : "text-ink-secondary"}`} title={title}>{title}</span>
      {children}
    </>
  );
  return (
    <ContextMenu items={items}>
      {onOpen ? <Pressable onClick={onOpen} className={`focus-ring ${ROW} transition-colors duration-fast hover:bg-hover`}>{body}</Pressable> : <div className={ROW}>{body}</div>}
    </ContextMenu>
  );
}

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

/** It started, and where it is now. */
function Started({ line, task, onOpen, asked }: LineProps & { asked: boolean }) {
  const who = useWho();
  const { items, dialog } = useLineMenu(line, task);
  const agent = line.work === "agent" ? who(line) : "";
  const state: WorkState | null = task && line.waiting ? "asks" : task ? taskState(task) : line.state ? workState({ state: line.state as Parameters<typeof workState>[0]["state"] }, line.waiting) : null;
  const latest = useTeamTask(line.work === "agent" && state === "working" ? line.ref : null).data?.steps?.at(-1)?.tool;
  const step = latest ? stepNow(latest) : "";
  const held = state === "working" && Boolean(line.held);
  const working = state === "working" && !held;
  const word = state && state in STATE_WORDS ? t(STATE_WORDS[state as keyof typeof STATE_WORDS]) : "";
  const written = task?.needs ? [] : (task?.messages ?? []).filter(waitsForSend);
  const own = task && task.started && !task.start_at && written.length && state !== "done" && state !== "canceled" ? written : [];
  return (
    <div data-testid="work" data-state={state ?? undefined} className="-mt-1 flex flex-col gap-2">
      {dialog}
      <Arc title={line.title} strong={working || state === "asks" || state === "next"} items={items} onOpen={onOpen}>
        {/* What it asks stands where it came back, if it did. */}
        {line.waiting && !asked ? <Side asks>{t("work.asks", { agent: who(line) })}</Side> : (
          <Side>
            <span>{[working ? agent || t("work.working") : agent, held ? line.held : working ? agent && step : word].filter(Boolean).join(" · ")}</span>
            {working ? <Dots /> : null}
            {state === "done" ? <Tick /> : null}
            {task && state === "next" ? <WhereTaskIs task={task} /> : null}
          </Side>
        )}
      </Arc>
      {/* What it wrote and may not send by itself. */}
      {own.map((message) => <PreparedMessageCard key={message.id} message={message} />)}
      {task && own.length > 1 ? <TaskFoot task={task} bare /> : null}
    </div>
  );
}

/** What came back, for the box's top line. */
function causeOf({ kind, work }: SessionLine, agent: string) {
  if (kind === "asked") return t("work.asks", { agent });
  if (work === "task") return t(kind === "finished" ? "trigger.taskDone" : kind === "stopped" ? "trigger.taskStopped" : "trigger.taskNeedsYou");
  return t(kind === "said" ? "trigger.wrote" : kind === "finished" ? "trigger.replied" : kind === "stopped" ? "trigger.stopped" : "trigger.failed", { agent });
}

/** Said to it while it works, or to send its work back: this chat's agent's own doing, so one plain line. */
function Told({ line, task, onOpen }: LineProps) {
  const who = useWho();
  const { items, dialog } = useLineMenu(line, task);
  const said = plainText(line.text ?? "");
  return (
    <div data-testid="work-told" className="-mt-1">
      {dialog}
      <Arc title={t("work.toldAgent", { agent: who(line) })} items={items} onOpen={onOpen}>
        <span title={said} className="min-w-0 flex-1 truncate text-sm text-ink-muted">{said}</span>
      </Arc>
    </div>
  );
}

/** Something came back from it. `words` when the chat itself says nothing about it. */
function Back({ line, task, onOpen, words }: LineProps & { words: boolean }) {
  const who = useWho();
  const { items, dialog } = useLineMenu(line, task);
  const { kind, answered } = line;
  const asks = kind === "asked";
  // Only the last thing a task needs is still open, and it's settled where it's shown.
  const open = line.work === "task" && !line.question && !answered && (asks || kind === "failed") && task?.needs && task.done_by === "posty" ? task : null;
  // The buttons say what's needed, unless they only take a yes to what was found.
  const shown = line.question ? false : open && !yesStep(open) ? false : asks || kind === "said" || line.work === "task" || words;
  return (
    <div data-testid="work-returned" data-kind={kind} className="flex flex-col gap-3">
      {dialog}
      <Trigger mark={<Curve up />} cause={causeOf(line, who(line))} time={line.time} asks={asks && !answered} items={items} onPress={onOpen}>
        {line.title}{noReport(line) ? <span className="text-ink-muted"> · {noReport(line)}</span> : null}
      </Trigger>
      {shown && line.text ? <div data-testid="work-words"><Markdown text={line.text} sources={line.sources ?? []} /></div> : null}
      {line.question ? <QuestionBack id={line.question} session={line.waiting ? line.session ?? null : null} text={line.text ?? ""} answered={line.answered ?? false} answer={line.answer ?? null} /> : null}
      {open ? <TaskFoot task={open} bare {...(onOpen ? { onOpen } : {})} /> : null}
    </div>
  );
}

/** Several that came back together: one curve, and each of them a press away. */
function Together({ lines, onOpen }: { lines: readonly SessionLine[]; onOpen: (line: SessionLine) => (() => void) | undefined }) {
  const who = useWho();
  const title = t("work.sessions", { count: lines.length });
  return (
    <div data-testid="work-returned" data-kind="together" className="mt-2 flex">
      <Popover label={title} align="start" size="menu" trigger={
        <Pressable className={TRIGGER_BOX}><TriggerWords mark={<Curve up />} cause={t("trigger.back")} time={lines.at(-1)!.time} pressable>{title}</TriggerWords></Pressable>}>
        <ul className="max-h-popover-fit overflow-y-auto p-1">
          {lines.map((line) => {
            const go = onOpen(line);
            const row = "flex w-full items-center gap-3 rounded-md px-3 py-2 text-left";
            const body = <><StateMark state={line.state ? MARK[workState({ state: line.state as Parameters<typeof workState>[0]["state"] }, line.waiting)] : line.kind === "finished" ? "done" : "stopped"} /><span className="min-w-0 flex-1 truncate text-md text-ink-primary" title={line.title}>{line.title}</span><Side>{[who(line), noReport(line)].filter(Boolean).join(" · ")}</Side></>;
            return <li key={line.id}>{go ? <Pressable onClick={go} className={`focus-ring ${row} transition-colors duration-fast hover:bg-hover`}>{body}</Pressable> : <div className={row}>{body}</div>}</li>;
          })}
        </ul>
      </Popover>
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
    return line.kind === "started" ? <Started key={line.id} line={line} task={task} onOpen={onOpen(line)} asked={(all ?? []).some((one) => asksNow(one) && one.work === line.work && one.ref === line.ref)} /> : line.kind === "told" ? <Told key={line.id} line={line} task={task} onOpen={onOpen(line)} /> : <Back key={line.id} line={line} task={task} onOpen={onOpen(line)} words={words} />;
  };
  // With nothing said about them, each says its own.
  return <>{groupLines(lines).map((group) => (group.length > 1 && !words ? <Together key={group[0]!.id} lines={group} onOpen={onOpen} /> : group.map(draw)))}</>;
}

/** Work being handed over, until it's saved, or that wasn't. */
export function HandingOver({ part }: { part: ToolPart }) {
  const output = typeof part.output === "string" ? part.output : null;
  const refused = part.state === "output-denied" || part.state === "output-error" || saidNotDone(output);
  const title = String(part.input?.title || part.input?.objective || "");
  if (!title && !refused) return null;
  return (
    <div data-testid="work" data-state={refused ? "stopped" : "working"} className="-mt-1">
      <Arc title={title} strong={!refused}>
        {refused ? <span className="shrink-0 text-sm text-status-danger" title={part.errorText ?? output ?? ""}>{t("work.notGiven")}</span> : part.output === undefined ? <Side><Dots /></Side> : null}
      </Arc>
    </div>
  );
}

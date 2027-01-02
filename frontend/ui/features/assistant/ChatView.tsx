"use client";

import { inlineMentions } from "@/ui/client/messageIdentity";
import { useRouter } from "next/navigation";
import { useAssistantIfAny } from "@/ui/features/assistant/AssistantProvider";
import { RoomPostyReply } from "./RoomPostyReply";
import { TaskCards, useChatTasks } from "@/ui/features/planner/TaskCards";
import { placeTasks } from "@/ui/features/planner/placeTasks";
import { PreparedMessageCard } from "@/ui/features/planner/TaskParts";
import { RoutineProposals } from "@/ui/features/agent/RoutineProposals";
import { copyText } from "@/ui/client/browser";
import { useChat } from "@ai-sdk/react";
import { useQueryClient } from "@tanstack/react-query";
import { DefaultChatTransport, type UIMessage } from "ai";
import { type ComponentProps, Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiRequestError, query } from "@/ui/client/api";
import { useDeveloperOptions } from "@/ui/client/settings";
import { useEvents } from "@/ui/client/events";
import { useTimeOnly } from "@/ui/client/format";
import { useAgentName } from "@/ui/client/work";
import { setChatDraft, useAttach, isManagedSession, useChatDraft, groupApprovals, takeFirstMessage, useAnswerSession, useApprovals, useChooseVersion, useModelCall, useRateMessage, useSession, useSetSessionModel, useStopSession, useMarkSeen, useQueueMessage, useWakeUps } from "@/ui/client/sessions";
import { useCompactSession, useSessionContext, usePrepared, useSessionLines, useSetContext } from "@/ui/client/work";
import { Icon, type IconName } from "@/ui/icons";
import { useDateTime } from "@/ui/client/format";
import { MessageSources } from "./MessageSources";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { WavyDivider } from "@/ui/primitives/WavyDivider";
import type { MenuItem } from "@/ui/primitives/Menu";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Presence, Rise, RiseButton, Swap } from "@/ui/primitives/Motion";
import { Pressable } from "@/ui/primitives/Pressable";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { useToast } from "@/ui/primitives/Toast";
import { Tooltip } from "@/ui/primitives/Tooltip";
import { useLeadName } from "@/ui/client/home";
import { askPlaceholder } from "./askPlaceholder";
import { t, type StringKey } from "@/ui/strings";
import { ApprovalGroupCard, MailCard, ResultCard, TriageCard } from "./Cards";
import { QuestionPart } from "./Question";
import { PreferenceLine } from "./PreferenceLine";
import { savedPreference } from "./preference";
import { InstallCard } from "./InstallCard";
import { type Giver, NeedsAnswer, Said, SentUp, useAgentCard, useChatTask, useOpenChat } from "./Work";
import { HandingOver, SessionLines } from "./SessionLines";
import { placeLines, type PlacedLines } from "./placeLines";
import { placeTalk, sentText } from "./workTalk";
import type { Attached } from "@/ui/shell/things";
import { useFocusOnAdd } from "./useFocusOnAdd";
import { SentTiles, useAttaching } from "./Attaching";
import { ModelPicker } from "./ChatControls";
import { useNewChatIfAny } from "./newChat";
import { Composer, type ScreenAction } from "./Composer";
import { QueuedMessages } from "./QueuedMessages";
import { Markdown } from "./Markdown";
import { useAgentCards } from "@/ui/client/work";
import { Mascot } from "@/ui/primitives/Mascot";
import { factsOf, failureOf, roomReplyNeedsAttention, followUpsOf, sourcesOf, isFinished, mergeResults, showsItsWork, splitQuote, textOf, timeOf, toBlocks, toolName, type Shown, type ToolPart, type Versions, installedName, approvalCall } from "./parts";
import { MadePicture } from "./MadePicture";
import { ThinkingTrace } from "./ThinkingTrace";
import { inkFor, splitMentions } from "./people";
import { useRoomActions } from "./RoomActions";
import { askAbout, NewLine, placeRoomMessages, type OpenAt, RoomBar, roomAsChat, startedInRoom, useRoomLines } from "./RoomMessages";
import { Trigger } from "./Trigger";
import { PastWakeUp, WaitingWakeUps, WakeUpMarker } from "./WakeUps";
import { isWaiting, placeWakeUps } from "./placeWakeUps";
import type { ShownMessage, TeamMessage, WakeUp } from "@/ui/client/contracts.generated";

// What propose_task answers in a chat that shows the task as a card (backend agent/task_setup.py).
const SET_UP_HERE = /^(Saved \[task:|Started\.|Not set up yet\.)/;
const COPIED_MS = 1500;
// Near enough to the end that the "to the latest" arrow isn't needed.
const FOLLOW_WITHIN_PX = 96;
// How long after opening the chat keeps to its bottom while late parts draw (sources, steps).
const SETTLE_MS = 1500;
// Written the way the person would say it, with a small line saying what really sent it.
const tokensOf = (count: number) => (count >= 1000 ? `${Math.round(count / 1000)}K` : String(count));

const ORIGIN: Readonly<Record<string, readonly [IconName, StringKey]>> = {
  mail: ["fromEmail", "chat.origin.mail"],
  "mail-hourly": ["time", "chat.origin.hourly"],
  "mail-learn": ["memory", "chat.origin.learn"],
  setup: ["chat", "chat.origin.setup"],
  schedule: ["schedules", "chat.origin.schedule"],
  event: ["activity", "chat.origin.event"],
};

function ActionButton({ label, hint, pressed, disabled, onClick, children }: { label: string; hint?: string; pressed?: boolean; disabled?: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <Tooltip content={hint ?? label}>
      <Pressable aria-label={label} {...(pressed === undefined ? {} : { "aria-pressed": pressed })} disabled={disabled} onClick={onClick} className={`inline-flex h-5 w-5 items-center justify-center rounded-sm transition-colors duration-fast hover:bg-hover hover:text-ink-primary disabled:cursor-not-allowed disabled:text-ink-faint ${pressed ? "text-ink-primary" : "text-ink-muted"}`}>
        {children}
      </Pressable>
    </Tooltip>
  );
}

function CopyAction({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <ActionButton
      label={copied ? t("chat.copied") : label}
      onClick={() =>
        void copyText(text).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), COPIED_MS);
        })
      }
    >
      <Swap value={copied}>
        <Icon name={copied ? "check" : "copy"} className="h-3 w-3" />
      </Swap>
    </ActionButton>
  );
}

/** "What it was fed": this answer's run, its prompt, memory and changes (IL-7). */
function FedAction({ turn }: { turn: number }) {
  const router = useRouter();
  return (
    <ActionButton label={t("run.open")} onClick={() => router.push(`/run/${turn}`)}>
      <Icon name="memory" className="h-3 w-3" />
    </ActionButton>
  );
}

/** Developer options: every model call of this answer as the server sent it, so a reply shown
 *  wrong can be pasted exactly (2026-12-02). Masked values stay masked. */
function CopyRawAction({ session, turn }: { session: string; turn: number }) {
  const toast = useToast();
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    const calls = (await query("modelReplies.get", { session, turn })).calls ?? [];
    if (!calls.length) {
      toast({ title: t("chat.copyRaw.none") });
      return;
    }
    const text = calls.map((call, index) => `--- model call ${index + 1} of ${calls.length} · ${call.model} · ${call.status}${call.error ? ` · ${call.error}` : ""} · ${call.time}\n${call.text}`).join("\n\n");
    await copyText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), COPIED_MS);
  };
  return (
    <ActionButton label={copied ? t("chat.copied") : t("chat.copyRaw")} onClick={() => void copy()}>
      <Swap value={copied}>
        <Icon name={copied ? "check" : "logs"} className="h-3 w-3" />
      </Swap>
    </ActionButton>
  );
}

/** Which agent answered and the plugin its file came with, so a surprising answer can be traced. */
function BuiltFrom({ built }: { built: NonNullable<ReturnType<typeof factsOf>["built"]> }) {
  const name = useAgentName();
  const agent = name(built.agent ?? "");
  if (!agent) return null;
  return (
    <span data-testid="built-from" title={built.card ? t("chat.built.version", { version: built.card }) : undefined} className="text-sm text-ink-muted">
      {built.plugin ? t("chat.built.withPlugin", { agent, plugin: built.plugin }) : agent}
    </span>
  );
}

function MessageTime({ value }: { value: string | null }) {
  const format = useTimeOnly();
  return value ? <time dateTime={value} className="text-sm tabular-nums text-ink-muted">{format(value)}</time> : null;
}

/** What a person wrote: the person's own on the right; in a messenger room, everyone else's on the
 *  left under their name, with the same bubble and the same actions (2026-12-06). */
function UserMessage({ message, onEdit, note, side = "right", name, extra, namesMe = false, persistentTime = false, verifiedMentions }: { verifiedMentions?: readonly { source_person_id: string; display_name?: string }[]; persistentTime?: boolean; message: UIMessage; onEdit?: (text: string, attached: readonly Attached[]) => void; note?: React.ReactNode; side?: "right" | "left"; name?: string; extra?: React.ReactNode; namesMe?: boolean }) {
  const text = textOf(message);
  const { quote, rest } = splitQuote(text);
  const { origin, attached = [] } = factsOf(message);
  const source = origin ? ORIGIN[origin] : undefined;
  // Nobody typed it: what started it, like a wake-up or another agent.
  if (source) {
    return (
      <Rise as="article" data-testid="user-message">
        <Trigger mark={<Icon name={source[0]} className="h-4 w-4 shrink-0" />} cause={t(source[1])} time={timeOf(message)} items={[{ id: "copy", label: t("menu.copy"), icon: "copy", onSelect: () => void copyText(text) }]}>{text}</Trigger>
      </Rise>
    );
  }
  return (
    <Rise as="article" data-testid="user-message" className={`group flex flex-col gap-1 ${side === "left" ? "items-start" : "items-end"}`}>
      {name ? <span className={`text-sm font-medium ${inkFor(name)}`}>{name}</span> : null}
      <SentTiles items={attached} />
      {/* Yours in the accent's fill, theirs on raised paper, and one that names you edged in wax,
          so who said what reads at a glance (2026-12-08). */}
      <div data-names-me={namesMe || undefined} className={`max-w-full whitespace-pre-wrap break-words rounded-sm px-3 py-2 text-md ${side === "left" ? `bg-surface-card text-ink-primary ${namesMe ? "border-l-2 border-l-seal-wax" : ""}` : "bg-accent-fill text-accent-fillOn"}`}>
        {quote ? <blockquote className={`border-l-2 border-line-strong pl-3 text-ink-secondary ${rest ? "mb-2" : ""}`}>{quote}</blockquote> : null}
        {verifiedMentions ? inlineMentions(rest, verifiedMentions).map((part, at) => part.userId ? <mark key={at} data-mention-id={part.userId} title={part.userId} className="rounded-sm bg-chat-mention px-1 font-medium text-chat-mentionInk">{part.text}</mark> : part.text) : splitMentions(rest).map((part, at) => (part.mention ? <mark key={at} className="rounded-sm bg-chat-mention px-1 font-medium text-chat-mentionInk">{part.text}</mark> : part.text))}
      </div>
      {note ? <p data-testid="message-note" className="flex items-center gap-1 text-sm text-ink-muted">{note}</p> : null}
      <div className={`flex items-center gap-1 transition-opacity duration-fast focus-within:opacity-100 group-hover:opacity-100 ${persistentTime ? "" : "opacity-0"}`}>
        <MessageTime value={timeOf(message)} />
        <CopyAction text={text} label={t("chat.copy")} />
        {onEdit ? <ActionButton label={t("chat.edit")} onClick={() => onEdit(text, attached)}>
          <Icon name="edit" className="h-3 w-3" />
        </ActionButton> : null}
        {extra}
      </div>
    </Rise>
  );
}

function Rating({ turn, initial }: { turn: number; initial: "up" | "down" | null | undefined }) {
  const rate = useRateMessage();
  const [value, setValue] = useState(initial ?? null);
  const choose = (choice: "up" | "down") => {
    const before = value;
    const next = value === choice ? null : choice;
    setValue(next);
    rate.mutate({ turn, value: next }, { onError: () => setValue(before) });
  };
  return (
    <>
      <ActionButton label={t("chat.like")} pressed={value === "up"} onClick={() => choose("up")}>
        <Icon name="like" className="h-3 w-3" />
      </ActionButton>
      <ActionButton label={t("chat.dislike")} pressed={value === "down"} onClick={() => choose("down")}>
        <Icon name="dislike" className="h-3 w-3" />
      </ActionButton>
    </>
  );
}

function VersionSwitcher({ versions, disabled, onChoose }: { versions: Versions; disabled: boolean; onChoose: (turn: number) => void }) {
  const { turns, current } = versions;
  const go = (index: number) => {
    const turn = turns[index];
    if (turn !== undefined) onChoose(turn);
  };
  return (
    <span data-testid="versions" className="flex items-center text-sm tabular-nums text-ink-muted">
      <ActionButton label={t("chat.version.previous")} disabled={disabled || current === 0} onClick={() => go(current - 1)}>
        <Icon name="previous" className="h-3 w-3" />
      </ActionButton>
      {t("chat.version.count", { current: current + 1, total: turns.length })}
      <ActionButton label={t("chat.version.next")} disabled={disabled || current === turns.length - 1} onClick={() => go(current + 1)}>
        <Icon name="chevronRight" className="h-3 w-3" />
      </ActionButton>
    </span>
  );
}

/** Who answered, shown when it isn't the chat's own agent, so "@mail" replies say they're from it. */
function Byline({ agent }: { agent: string }) {
  const card = (useAgentCards().data?.cards ?? []).find((item) => item.id === agent);
  if (!card) return null;
  return (
    <p data-testid="reply-byline" className="flex items-center gap-2 text-sm text-ink-secondary">
      <Mascot seed={card.mascot.seed} shape={card.mascot.style} name={card.name} size="sm" />
      <span>{t("chat.byline", { agent: card.name, handle: card.handle })}</span>
    </p>
  );
}

/** The tool calls a block is made of. */
const callsOf = (block: Shown): string[] => (block.kind === "trace" ? block.steps.flatMap((step) => ("toolCallId" in step ? [step.toolCallId] : [])) : block.kind === "results" ? block.parts.map((part) => part.toolCallId) : block.kind === "card" ? [block.part.toolCallId] : []);

function AssistantMessage({ message, session, ownAgent, running, isLast, onFollowUp, followUpsDisabled, canRetry, onRetry, onChooseVersion, roomAgent, full, lines, sent }: { full: boolean; sent?: { to: Giver; text: string } | undefined; lines: PlacedLines["calls"]; roomAgent?: string; message: UIMessage; session: string; ownAgent: string | undefined; running: boolean; isLast: boolean; onFollowUp: (text: string) => void; followUpsDisabled: boolean; canRetry: boolean; onRetry: () => void; onChooseVersion: (turn: number) => void }) {
  const approvals = useApprovals();
  const developer = useDeveloperOptions();
  const pending = useMemo(() => new Map((approvals.data?.approvals ?? []).filter((item) => item.session === session).map((item) => [approvalCall(item.tool_call_id), item])), [approvals.data, session]);
  // Messages kept ready for the person's Send, each shown where it was written.
  const prepared = usePrepared(session).data?.messages;
  const ready = useMemo(() => new Map((prepared ?? []).map((one) => [approvalCall(one.call ?? ""), one.message])), [prepared]);
  const blocks = toBlocks(message, new Set([...pending.keys(), ...ready.keys()]));
  const merged = mergeResults(blocks, pending);
  const groups = groupApprovals([...pending.values()]);
  const text = textOf(message);
  const failure = failureOf(message);
  const followUps = followUpsOf(message);
  const sources = sourcesOf(message);
  const settled = !running || !isLast;
  const { turn, feedback, versions, thread, agent, built } = factsOf(message);
  const menu: MenuItem[] = [
    ...(text ? [{ id: "copy", label: t("menu.copy"), onSelect: () => void copyText(text) }] : []),
    ...(canRetry ? [{ id: "retry", label: t("menu.retry"), icon: "retry" as const, onSelect: onRetry }] : []),
  ];
  // What went to the session that gave the work is a message to it; the rest was only said here.
  const texts = merged.flatMap((block) => (block.kind === "text" ? [block] : []));
  const sentKey = sent ? texts[sentText(texts.map((block) => block.text), sent.text)]?.key : undefined;
  const drawn = (block: Shown, handed: boolean) => {
    if (block.kind === "text") {
      const words = <Markdown key={block.key} text={block.text} sources={sources} />;
      return sent && block.key === sentKey ? <SentUp key={block.key} giver={sent.to}>{words}</SentUp> : words;
    }
    if (block.kind === "trace") return <ThinkingTrace key={block.key} steps={block.steps} running={running && isLast && block.key === blocks[blocks.length - 1]?.key} />;
    if (block.kind === "results") {
      // A task set up here has its own card under the messages.
      const shown = block.parts.filter((part) => toolName(part) !== "propose_task" || (isFinished(part) && !SET_UP_HERE.test(String(part.output))));
      return shown.length ? <ResultCard key={block.key} parts={shown} /> : null;
    }
    const { part } = block;
    const name = toolName(part);
    const written = ready.get(approvalCall(part.toolCallId));
    if (written) return <PreparedMessageCard key={block.key} message={written} />;
    const picture = name === "make_picture" ? /\[doc:(u:\d+)\]/.exec(String(part.output))?.[1] : undefined;
    if (picture) return <MadePicture key={block.key} picture={picture} />;
    if (name === "ask_user") return <QuestionPart key={block.key} part={part} session={session} />;
    if (name === "send_mail") return <MailCard key={block.key} part={part} approval={pending.get(part.toolCallId)} />;
    if (name === "record_triage") return <TriageCard key={block.key} part={part} thread={thread} />;
    // Work handed over is the session's own line, right below.
    if (name === "team_assign") return handed ? null : <HandingOver key={block.key} part={part} />;
    // Saved or suggested, it's a line; still waiting for a yes, it falls through to the approval card.
    if (name === "write_memory" && savedPreference(part.output)) return <PreferenceLine key={block.key} part={part} />;
    if (installedName(part)) return <InstallCard key={block.key} part={part} />;
    // The first of a group speaks for the rest.
    const group = groups.find((items) => items.some((item) => approvalCall(item.tool_call_id) === part.toolCallId));
    return group?.[0] && approvalCall(group[0].tool_call_id) === part.toolCallId ? <ApprovalGroupCard key={block.key} approvals={group} /> : null;
  };
  const answer = (
    <ContextMenu items={settled ? menu : []}>
    <article data-testid="agent-message" className="group flex flex-col gap-3">
      {agent && ownAgent && agent !== ownAgent ? <Byline agent={agent} /> : null}
      {merged.map((block, index) => {
        const here = callsOf(block).flatMap((call) => lines.get(call) ?? []);
        return (
          <Fragment key={block.key}>
            {drawn(block, here.some((line) => line.kind === "started"))}
            {/* The chat's own words after it say what came of it; until they're written, only that it did. */}
            <SessionLines lines={here} chat={session} full={full} words={settled && !merged.slice(index + 1).some((next) => next.kind === "text")} />
          </Fragment>
        );
      })}
      {failure ? <ErrorState title={t("sessions.failed")} description={failure} /> : null}
      {settled && !pending.size && merged.length + (failure ? 1 : 0) > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
        {/* It stays in view, because the rest of the bar only shows on hover. */}
        <MessageSources sources={sources} />
        <div className="flex items-center gap-1 opacity-0 transition-opacity duration-fast focus-within:opacity-100 group-hover:opacity-100">
          {text ? <CopyAction text={text} label={t("chat.copy")} /> : null}
          {developer && turn !== undefined ? <CopyRawAction session={session} turn={turn} /> : null}
          {turn !== undefined ? <Rating turn={turn} initial={feedback} /> : null}
          {turn !== undefined ? <FedAction turn={turn} /> : null}
          {canRetry ? (
            <ActionButton label={t("chat.retry")} hint={t("chat.retry.hint")} onClick={onRetry}>
              <Icon name="retry" className="h-3 w-3" />
            </ActionButton>
          ) : null}
          {versions && isLast && canRetry ? <VersionSwitcher versions={versions} disabled={!canRetry} onChoose={onChooseVersion} /> : null}
          <MessageTime value={timeOf(message)} />
          {built ? <BuiltFrom built={built} /> : null}
        </div>
        </div>
      ) : null}
      {settled && followUps.length && !followUpsDisabled ? (
        <ul aria-label={t("chat.followUps")} className="flex flex-col">
          {followUps.map((question) => (
            <li key={question}>
              <Pressable disabled={followUpsDisabled} onClick={() => onFollowUp(question)} className="focus-ring flex w-full items-center gap-2 py-2 text-left text-md text-ink-secondary transition-colors duration-fast hover:text-ink-primary disabled:cursor-not-allowed disabled:text-ink-faint">
                <Icon name="followUp" className="h-3 w-3 shrink-0 text-ink-muted" />
                {question}
              </Pressable>
            </li>
          ))}
        </ul>
      ) : null}
    </article>
    </ContextMenu>
  );
  if (!roomAgent) return answer;
  return <RoomPostyReply turn={turn} agent={roomAgent} preview={text} mustShow={!settled || pending.size > 0 || roomReplyNeedsAttention(message)}>{answer}</RoomPostyReply>;
}

/** What the model was sent for this chat's last answer, opened with /prompt. */
export function FinalPrompt({ session, open, onOpenChange }: { session: string; open: boolean; onOpenChange: (open: boolean) => void }) {
  const [masked, setMasked] = useState(true);
  const call = useModelCall(session, open);
  return (
    <Dialog title={t("sessions.prompt.title")} description={t("sessions.prompt.description")} shape="drawer" open={open} onOpenChange={onOpenChange}>
      <div className="flex flex-col gap-3 overflow-y-auto">
        <div>
          <Button onClick={() => setMasked((current) => !current)}>{t(masked ? "sessions.prompt.showReal" : "sessions.prompt.showMasked")}</Button>
        </div>
        {call.isPending ? <Skeleton className="h-6 w-full" /> : null}
        {call.isError ? <p className="text-md text-ink-muted">{t("sessions.prompt.none")}</p> : null}
        {call.data?.layers.map((layer) => (
          <section key={layer.name} data-testid="prompt-layer">
            <h3 className="mb-1 text-md font-medium text-ink-primary">{layer.name}</h3>
            <pre className="max-h-popover overflow-auto whitespace-pre-wrap break-words rounded-md bg-surface-sunken p-2 font-mono text-sm text-ink-secondary">{masked ? layer.masked : layer.real}</pre>
          </section>
        ))}
      </div>
    </Dialog>
  );
}

const wordsOf = (message: UIMessage | undefined) => message?.parts.flatMap((part) => (part.type === "text" ? [part.text] : [])).join("\n") ?? "";
const isBusy = (error: unknown) => error instanceof Error && error.message.includes('"session.busy"');

/** Says when there's no run to join after all, so what it left behind can be fetched, and when a
 *  run began just before this was sent, with the words, which the chat may no longer hold by then. */
class ChatTransport extends DefaultChatTransport<UIMessage> {
  onEnded: () => void = () => {};
  onBusy: (words: string) => void = () => {};
  override async sendMessages(options: Parameters<DefaultChatTransport<UIMessage>["sendMessages"]>[0]) {
    try {
      return await super.sendMessages(options);
    } catch (error) {
      if (isBusy(error)) this.onBusy(options.trigger === "submit-message" ? wordsOf(options.messages.at(-1)) : "");
      throw error;
    }
  }
  override async reconnectToStream(options: Parameters<DefaultChatTransport<UIMessage>["reconnectToStream"]>[0]) {
    const stream = await super.reconnectToStream(options);
    if (!stream) this.onEnded();
    return stream;
  }
}

/** The one conversation view: the dock, the session page and setup all use it. */
/** The message box with this chat's unsent words, including ones put there from elsewhere. */
function DraftComposer({ chat, onSubmit, ...props }: Omit<ComponentProps<typeof Composer>, "value" | "onChange" | "onSubmit"> & { chat: string; onSubmit: (text: string) => void }) {
  const [text, setText] = useChatDraft(chat, "");
  return <Composer {...props} value={text} onChange={setText} onSubmit={() => onSubmit(text)} />;
}

export function ChatView({ id, initial, active, footer, full = false, autoFocus = false, at }: { id: string; initial: UIMessage[]; active: boolean; footer?: React.ReactNode; full?: boolean; autoFocus?: boolean; at?: OpenAt }) {
  const transport = useMemo(
    () =>
      new ChatTransport({
        api: "/api/sessions/chat",
        // The backend keeps the history, so it only needs what was just typed.
        prepareSendMessagesRequest: ({ messages, trigger }) => {
          return { body: { id, text: wordsOf(messages.at(-1)), acknowledge_managed: true, ...(trigger === "regenerate-message" ? { retry: true } : {}) } };
        },
      }),
    [id],
  );
  const chat = useChat({ id, transport, messages: initial, resume: active });
  const { sendMessage, setMessages, regenerate, resumeStream, clearError, messages, status } = chat;
  const stop = useStopSession();
  const queueMessage = useQueueMessage();
  const { mutate: queueWords } = queueMessage;
  const markSeen = useMarkSeen();
  const agentNames = useAgentName();
  const session = useSession(id);
  // Until the chat is read, its agent isn't known: the lead's name stands in.
  const lead = useLeadName();
  const agentName = agentNames(session.data?.session.agent) || lead;
  // A room's chat: the room's own messages show in it, with Posty's turns among them.
  const room = session.data?.session.room ?? 0;
  const roomLines = useRoomLines(room, at?.message ?? null);
  // An agent's own chat. What's written here goes to that agent, whoever gave it the work.
  const work = useChatTask(id);
  const managed = isManagedSession(session.data?.session) || Boolean(work);
  // An agent at work on a task is written to like Posty, so things go beside that too.
  const takesThings = !managed || Boolean(work);
  const cardOf = useAgentCard();
  const giver = work && work.task.assigner !== "person" ? cardOf(work.task.assigner)?.name : undefined;
  const talk = useMemo(() => (work ? placeTalk(work.messages, messages.map((message) => ({ role: message.role, origin: factsOf(message).origin, time: timeOf(message), text: textOf(message) })), work.task.owner) : null), [work, messages]);
  const giving = work?.task.assigner_session ?? "";
  const givingChat = useSession(giving).data?.session.title;
  const openChat = useOpenChat(full);
  // The session this one answers to. Work the person gave has none.
  const sendsTo: Giver | undefined = giver ? { name: givingChat, agent: giver, onOpen: givingChat && openChat ? () => openChat(giving) : undefined } : undefined;
  const lastSentBack = work?.messages.findLast((message) => message.kind === "reject")?.id;
  const said = (list: readonly TeamMessage[] | undefined) => (work ? (list ?? []).map((message) => <Said key={`said-${message.id}`} message={message} owner={work.task.owner} giver={sendsTo} closed={work.task.state === "rejected" && message.id === lastSentBack} />) : null);
  const asks = work?.task.state === "input_required";
  const format = useDateTime();
  const setModel = useSetSessionModel();
  const chooseVersion = useChooseVersion();
  const context = useSessionContext(id);
  const setContext = useSetContext();
  const attach = useAttach();
  const client = useQueryClient();
  const toast = useToast();
  const attaching = useAttaching({
    items: context.data?.items ?? [],
    add: (items) => attach.mutate({ id, refs: items.map((item) => item.ref) }, { onError: (error) => toast({ title: error.message, tone: "danger" }) }),
    remove: (ref) => setContext.mutate({ id, context: (context.data?.items ?? []).map((item) => item.ref).filter((other) => other !== ref) }),
  });
  const editor = useRef<HTMLTextAreaElement>(null);
  const answer = useAnswerSession();
  const approvals = useApprovals();
  // What's typed is the box's own: read here, every key would draw the whole chat again.
  const setText = useCallback((words: string) => setChatDraft(id, words), [id]);
  useFocusOnAdd(editor);
  const log = useRef<HTMLDivElement>(null);
  const aim = at?.message ? `[data-room-message="${at.message}"]` : at?.turn ? `[data-turn="${at.turn}"]` : null;
  // The chat scrolls by itself once, to the end when it opens. After that it never moves on its
  // own, so what's being read stays put while an answer arrives below (2026-12-02: being at the
  // end used to turn following back on, so it chased the answer after all).
  const opened = useRef(false);
  const [away, setAway] = useState(false);
  // Whether the chat keeps to its bottom: just after opening, until the person scrolls or types.
  const settling = useRef(0);
  const atBottom = useRef(true);
  // What the person sends slides to the top of the chat, and the answer then grows below it with
  // nothing scrolling, so it can be read as it's written (2026-12-02). Set by a send; the next
  // message of theirs that appears is the one put at the top.
  const anchorNext = useRef(false);
  const [anchored, setAnchored] = useState<string | null>(null);

  // What was in the box goes with the message, and the box is empty for the next one.
  const boxKey = useMemo(() => ["session-context", id], [id]);
  const say = (words: string) => {
    anchorNext.current = true;
    void sendMessage({ text: words, metadata: { time: new Date().toISOString(), attached: attaching.items } });
    client.setQueryData(boxKey, { items: [] });
  };
  useEffect(() => {
    // useChat stops the chat when an effect is cleaned up, which React's checks do once on mount.
    const timer = setTimeout(async () => {
      const first = takeFirstMessage(id);
      if (!first) return;
      anchorNext.current = true;
      const box = await client.ensureQueryData({ queryKey: boxKey, queryFn: () => query("session.context", { id }) }).catch(() => ({ items: [] }));
      void sendMessage({ text: first, metadata: { time: new Date().toISOString(), attached: box.items } });
      client.setQueryData(boxKey, { items: [] });
    }, 0);
    return () => clearTimeout(timer);
  }, [id, sendMessage, client, boxKey]);
  // Not sent after all: what went with it is still in the box.
  const refused = Boolean(chat.error);
  useEffect(() => {
    if (refused) void client.invalidateQueries({ queryKey: boxKey });
  }, [refused, client, boxKey]);

  const working = status === "submitted" || status === "streaming";

  // Open and in view: what's here has been seen. Again whenever a run ends while it's in view.
  const { mutate: seen } = markSeen;
  useEffect(() => {
    if (working) return;
    const look = () => { if (document.visibilityState === "visible") seen(id); };
    look();
    document.addEventListener("visibilitychange", look);
    return () => document.removeEventListener("visibilitychange", look);
  }, [id, working, seen]);

  // An event or the clock can start a run while this is open. It appears here as it happens.
  const { subscribe } = useEvents();
  const busy = useRef(working);
  const behind = useRef(false);
  const catchUp = useCallback(async () => {
    behind.current = false;
    const view = await query("session.get", { id });
    setMessages(view.messages as unknown as UIMessage[]);
    if (view.active) void resumeStream();
  }, [id, resumeStream, setMessages]);
  // Sent just as a run started by itself: it waits its turn, like one written while it works.
  // The words come from what was sent: a chat read meanwhile no longer held them, and they were lost.
  useEffect(() => {
    transport.onBusy = (words) => {
      if (words) queueWords({ session: id, text: words }, { onError: (error) => { setText(words); toast({ title: error.message, tone: "danger" }); }, onSettled: () => { void client.invalidateQueries({ queryKey: boxKey }); void catchUp(); } });
      else void catchUp();
    };
    return () => { transport.onBusy = () => {}; };
  }, [transport, id, queueWords, setText, toast, client, boxKey, catchUp]);
  const late = isBusy(chat.error);
  useEffect(() => {
    if (late) clearError();
  }, [late, clearError]);
  // A run that ended between reading the chat and joining it left the chat without its answer.
  useEffect(() => {
    transport.onEnded = () => void catchUp();
    return () => { transport.onEnded = () => {}; };
  }, [transport, catchUp]);
  useEffect(() => {
    busy.current = working;
    if (!working && behind.current) void catchUp();
  }, [working, catchUp]);
  useEffect(
    () =>
      subscribe((event) => {
        const started = event.type === "agent.triggered" && event.payload.origin !== "person";
        // Waiting messages are sent by the app when the agent is free; catch up to show that run.
        const queued = event.type === "session.queueChanged";
        if (!(started || queued || event.type === "agent.held") || event.payload.session !== id) return;
        if (busy.current) behind.current = true;
        else void catchUp();
      }),
    [subscribe, id, catchUp],
  );

  const tools = messages.flatMap((message) => message.parts.filter((part) => part.type.startsWith("tool-"))) as unknown as ToolPart[];
  const asking = tools.some((part) => toolName(part) === "ask_user" && !isFinished(part));
  const deciding = (approvals.data?.approvals ?? []).some((item) => item.session === id);
  const waiting = working && (asking || deciding);

  useEffect(() => {
    if (anchorNext.current) {
      opened.current = true;
      const last = [...messages].reverse().find((message) => message.role === "user");
      if (last && last.id !== anchored) {
        anchorNext.current = false;
        setAnchored(last.id);
      }
      return;
    }
    if (opened.current || (!messages.length && !roomLines.messages.length)) return;
    // Opened at one place, the room's messages above it have to be there first.
    if (aim && !roomLines.messages.length) return;
    opened.current = true;
    const place = (box: HTMLElement) => {
      const target = aim ? box.querySelector<HTMLElement>(aim) : null;
      // Near the top, with a little of what came before.
      box.scrollTop = target ? box.scrollTop + target.getBoundingClientRect().top - box.getBoundingClientRect().top - box.clientHeight / 4 : box.scrollHeight;
    };
    if (log.current) place(log.current);
    // Parts that draw a moment later (sources, steps, an answer's actions) would leave the last
    // line short of the bottom, so it keeps to the bottom while they settle (2026-12-05).
    const until = performance.now() + SETTLE_MS;
    settling.current = until;
    const keep = () => {
      const box = log.current;
      if (!box || settling.current !== until || performance.now() > until) return;
      place(box);
      requestAnimationFrame(keep);
    };
    requestAnimationFrame(keep);
  }, [messages, anchored, roomLines.messages, aim]);
  // When the space for the conversation changes (queued messages, files or a longer draft below
  // it), the bottom stays in view if it was.
  useEffect(() => {
    const box = log.current;
    if (!box || typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(() => {
      if (atBottom.current) box.scrollTop = box.scrollHeight;
    });
    watch.observe(box);
    return () => watch.disconnect();
  }, []);
  // An answer growing below doesn't scroll anything, so the arrow says there's more to read.
  useEffect(() => {
    const box = log.current;
    if (box) setAway(box.scrollHeight - box.scrollTop - box.clientHeight >= FOLLOW_WITHIN_PX);
  }, [messages]);
  // Once its block is in place (it's at least as tall as the chat, so there's room), the sent
  // message is scrolled to the top, once. Nothing scrolls after that while the answer grows.
  useEffect(() => {
    const box = log.current;
    const row = anchored ? box?.querySelector<HTMLElement>(`[data-message="${CSS.escape(anchored)}"]`) : null;
    if (!box || !row) return;
    const top = box.scrollTop + row.getBoundingClientRect().top - box.getBoundingClientRect().top;
    box.scrollTo?.({ top: top - parseFloat(getComputedStyle(box).paddingTop || "0"), behavior: "smooth" });
  }, [anchored]);

  const submit = (text: string) => {
    if (roomActions.submit(text)) return;
    const words = text.trim();
    if (!words) return;
    if (asking) {
      answer.mutate({ id, answer: words });
      setText("");
      return;
    }
    if (attaching.waiting) return;
    // While the agent works, it waits its turn above the box, like a message to a busy person.
    if (working) {
      queueMessage.mutate({ session: id, text: words }, { onSettled: () => void client.invalidateQueries({ queryKey: boxKey }) });
      setText("");
      return;
    }
    say(words);
    setText("");
  };
  // Only fills the box, with what went along. Sending it is a new message, and nothing earlier changes.
  const edit = (words: string, attached: readonly Attached[]) => {
    setText(words);
    attaching.add(attached);
    requestAnimationFrame(() => {
      editor.current?.focus();
      editor.current?.setSelectionRange(words.length, words.length);
    });
  };
  // What / does here by itself: a new chat, or room made in this one.
  const startNew = useNewChatIfAny(full);
  const compact = useCompactSession();
  const [prompt, setPrompt] = useState(false);
  const screenAction = (action: ScreenAction) => {
    if (action === "new") startNew?.();
    else if (action === "prompt") setPrompt(true);
    else compact.mutate(id, { onSuccess: (result) => toast({ title: t(result.compacted ? "chat.compact.done" : "chat.compact.nothing") }), onError: (error) => toast({ title: error instanceof ApiRequestError ? error.detail.message : t("chat.compact.failed") }) });
  };
  const lastAssistant = messages.findLastIndex((message) => message.role === "assistant");
  const placed = useMemo(() => placeRoomMessages(room ? roomLines.messages : [], messages), [room, roomLines.messages, messages]);
  const allWakeUps = useWakeUps(id).data?.wakeups;
  // What a task waits with is the task's own to say.
  const wakeups = useMemo(() => allWakeUps?.filter((one) => one.task == null), [allWakeUps]);
  const lines = useSessionLines(id).data?.lines;
  const sessionLines = useMemo(() => placeLines(lines ?? [], messages), [lines, messages]);
  const chatTasks = useChatTasks(id);
  const tasks = placeTasks(chatTasks, messages, id);
  const markers = useMemo(() => placeWakeUps(wakeups ?? [], messages), [wakeups, messages]);
  const waitingWakeUps = (wakeups ?? []).filter(isWaiting);
  // The waiting ones whose marker is scrolled out of view.
  const [outOfView, setOutOfView] = useState<readonly number[]>([]);
  const markerHidden = useCallback((wakeup: number, hidden: boolean) => setOutOfView((now) => (now.includes(wakeup) === hidden ? now : hidden ? [...now, wakeup] : now.filter((one) => one !== wakeup))), []);
  const marker = (wakeup: WakeUp, ranAt?: string | null) => <WakeUpMarker key={`wakeup-${wakeup.id}`} wakeup={wakeup} agent={agentName} ranAt={ranAt ?? null} asks={waiting} onHidden={markerHidden} />;
  const bySourceId = useMemo(() => new Map(roomLines.messages.map((message) => [message.source_message_id, message])), [roomLines.messages]);
  const askRoom = (message: ShownMessage) => {
    const quoted = askAbout(message);
    setText(quoted);
    requestAnimationFrame(() => {
      editor.current?.focus();
      editor.current?.setSelectionRange(quoted.length, quoted.length);
    });
  };
  const roomActions = useRoomActions({
    room: room ? roomLines.view.data?.room : undefined,
    setText,
    focus: () => requestAnimationFrame(() => editor.current?.focus()),
    ask: askRoom,
    agent: agentName,
  });
  const roomBubbles = (list: readonly ShownMessage[] | undefined) =>
    (list ?? []).map((message, index, all) => (
      <Fragment key={`room-${message.id}`}>
        {message.id === roomLines.firstNew ? <NewLine /> : null}
        <ContextMenu items={roomActions.menu(message)}>
        <div data-testid="room-message" data-room-message={message.id} aria-current={message.id === at?.message || undefined} data-mine={message.from_me || undefined} className={`flex flex-col ${message.id === at?.message ? "rounded-lg bg-selected" : ""}`}>
          <UserMessage
            message={roomAsChat(message, message.reply_to ? bySourceId.get(message.reply_to) : undefined)}
            side={message.from_me ? "right" : "left"}
            // The name once per run of messages from the same person, as messengers show it.
            persistentTime
            verifiedMentions={message.mentions ?? []}
            namesMe={message.tags.includes("mentions_me")}
            {...(!message.from_me && (index === 0 || all[index - 1]!.sender_id !== message.sender_id || message.id === roomLines.firstNew) ? { name: message.sender } : {})}
            extra={message.deleted ? null : (
              <span data-testid="room-ask">
                <ActionButton label={t("rooms.askAbout", { agent: agentName })} onClick={() => askRoom(message)}>
                  <Icon name="chat" className="h-3 w-3" />
                </ActionButton>
              </span>
            )}
          />
        </div>
        </ContextMenu>
      </Fragment>
    ));

  // Everything from the message just sent on is one block (see "chat-current" below).
  const anchoredAt = anchored ? messages.findIndex((message) => message.id === anchored) : -1;
  const anchorAt = anchoredAt >= 0 ? anchoredAt : messages.length;
  const row = (message: UIMessage, index: number) => (
    <Fragment key={message.id}>
      <SessionLines lines={sessionLines.before.get(index)} chat={id} full={full} words={!(working && index === messages.length - 1) && !textOf(message)} />
      {room ? roomBubbles(placed.before.get(index)) : null}
      {room && startedInRoom(message) ? null : chatRow(message, index)}
      {markers.after.get(index)?.map((wakeup) => marker(wakeup))}
      <SessionLines lines={sessionLines.after.get(index)} chat={id} full={full} words />
      <TaskCards tasks={tasks.after.get(index)} session={id} />
    </Fragment>
  );
  const chatRow = (message: UIMessage, index: number) =>
    // Work that came back: its session's line says so, not words nobody typed.
    factsOf(message).origin === "task-report" ? null : factsOf(message).wakeup ? (
      markers.at.has(index) ? marker(markers.at.get(index)!, timeOf(message)) : <PastWakeUp time={timeOf(message)} wakeup={allWakeUps?.find((one) => one.id === factsOf(message).wakeup)} said={textOf(message)} />
    ) : factsOf(message).origin === "task" ? (
      // The task as it was given, or the news that started this run, from whoever said it.
      <Fragment key={message.id}>{said(talk?.at.get(index))}</Fragment>
    ) : message.role === "user" ? (
      <Fragment key={message.id}>
      {said(talk?.at.get(index))}
      <div data-message={message.id} className="flex flex-col">
        <UserMessage message={message} persistentTime={Boolean(room)} {...(!managed ? { onEdit: edit } : {})} {...(room ? { note: t("rooms.toAgent", { agent: agentName }) } : giver && (factsOf(message).origin ?? "person") === "person" ? { note: <><Icon name="check" className="h-3 w-3" />{t("work.told", { agent: giver })}</> } : {})} />
      </div>
      </Fragment>
    ) : (
      <Fragment key={message.id}>
        <AssistantMessage full={full} lines={sessionLines.calls} message={message} sent={sendsTo && talk?.sent.has(index) ? { to: sendsTo, text: talk.sent.get(index)! } : undefined} {...(room ? { roomAgent: agentName } : {})} session={id} ownAgent={session.data?.session.agent} running={working && !waiting} isLast={index === messages.length - 1} followUpsDisabled={working || managed} onFollowUp={say} canRetry={!managed && index === lastAssistant && !working} onRetry={() => void regenerate()} onChooseVersion={(turn) => chooseVersion.mutate({ id, turn }, { onSuccess: (view) => setMessages(view.messages as unknown as UIMessage[]) })} />
        {(session.data?.compactions ?? []).filter((entry) => entry.after_turn === factsOf(message).turn).map((entry) => (
          <WavyDivider key={entry.time}>{t("chat.compacted", { when: format(entry.time), before: tokensOf(entry.before_tokens), after: tokensOf(entry.after_tokens) })}</WavyDivider>
        ))}
      </Fragment>
    );
  // No "closed" line: each hand-over's row already says where its task is (2026-11-29).
  const thinking =
    working && !waiting && !showsItsWork(messages[messages.length - 1]) ? (
      <p data-testid="thinking-start" className="flex items-center gap-2 py-1 text-md text-ink-muted">
        <Icon name="loading" className="h-4 w-4 animate-spin motion-reduce:animate-none" />
        {t("generation.preparing")}
      </p>
    ) : null;

  const ending = (
    <>
      {said(talk?.end)}
      <SessionLines lines={sessionLines.end} chat={id} full={full} />
      {asks && !working ? <NeedsAnswer /> : null}
    </>
  );

  return (
    <div className="flex min-h-0 flex-1 flex-col" {...(takesThings ? attaching.drop : {})}>
      {/* Only in the side panel: on a page of its own a room has the chat's usual header (2026-12-08). */}
      {room && !full ? <RoomBar room={room} /> : null}
      <div className="relative min-h-0 flex-1">
        <div
          ref={log}
          role="log"
          aria-label={t("sessions.conversation")}
          onScroll={(event) => {
            const box = event.currentTarget;
            const gap = box.scrollHeight - box.scrollTop - box.clientHeight;
            atBottom.current = gap < 2;
            setAway(gap >= FOLLOW_WITHIN_PX);
          }}
          // The person's own scroll ends the keeping to the bottom at once.
          onWheel={() => { settling.current = 0; }}
          onTouchMove={() => { settling.current = 0; }}
          onKeyDown={() => { settling.current = 0; }}
          onPointerDown={() => { settling.current = 0; }}
          className="flex h-full flex-col gap-3 overflow-y-auto p-4"
        >
          {messages.slice(0, anchorAt).map(row)}
          {anchorAt < messages.length ? (
            // The exchange just sent is at least as tall as the chat, so its question can sit at
            // the top while the answer grows below; past that height it simply grows.
            <div data-testid="chat-current" className="flex min-h-full shrink-0 flex-col gap-3">
              {messages.slice(anchorAt).map((message, at) => row(message, anchorAt + at))}
              {ending}
              {markers.end.map((wakeup) => marker(wakeup))}
              {room ? roomBubbles(placed.after) : null}
              {thinking}
              <RoutineProposals session={id} />
              <TaskCards tasks={tasks.end} session={id} />
            </div>
          ) : (
            <>
              {ending}
              {markers.end.map((wakeup) => marker(wakeup))}
              {room ? roomBubbles(placed.after) : null}
              {thinking}
              <RoutineProposals session={id} />
              <TaskCards tasks={tasks.end} session={id} />
            </>
          )}
        </div>
        <Presence>
          {away ? (
            <RiseButton
              aria-label={t("chat.toLatest")}
              onClick={() => {
                setAway(false);
                log.current?.scrollTo?.({ top: log.current.scrollHeight, behavior: "smooth" });
              }}
              className="focus-ring absolute bottom-2 left-1/2 flex h-6 w-6 -translate-x-1/2 items-center justify-center rounded-full border border-line-subtle bg-surface-raised text-ink-secondary shadow-raised"
            >
              <Icon name="moveDown" className="h-3 w-3" />
            </RiseButton>
          ) : null}
        </Presence>
      </div>
      <div className="flex flex-col gap-2 p-3" onKeyDown={(event) => { if (event.key === "Escape" && roomActions.writing) roomActions.stop(); }}>
        {roomActions.dialogs}
        {chat.error ? <ErrorState title={t("sessions.failed")} description={chat.error.message} /> : null}
          {outOfView.length ? <WaitingWakeUps wakeups={waitingWakeUps} /> : null}
          <QueuedMessages session={id} agent={agentName} />
          {roomActions.strip}
          <DraftComposer
            chat={id}
            onSubmit={submit}
            busy={working && !asking}
            onStop={() => stop.mutate(id)}
            stopping={stop.isPending}
            disabled={deciding && !asking}
            attaching={takesThings ? attaching : undefined}
            placeholder={roomActions.placeholder ?? (asking || deciding || room || asks || managed ? t(asking ? "chat.placeholder.answer" : deciding ? "chat.placeholder.decide" : room ? "rooms.placeholder" : asks ? "work.answer" : "work.message", { agent: agentName }) : askPlaceholder(agentName))}
            label={t("sessions.prompt")}
            inputRef={editor}
            // Where the chat is all there is (quick ask), the cursor is in its box at once.
            autoFocus={autoFocus}
            {...(!managed ? { onAction: screenAction } : {})}
            trailing={!managed && !roomActions.strip ? <ModelPicker value={{ model: session.data?.session.model ?? null, effort: session.data?.session.effort ?? null }} onChange={(choice) => setModel.mutate({ id, ...choice })} /> : null}
          />

          {footer}
          <FinalPrompt session={id} open={prompt} onOpenChange={setPrompt} />
      </div>
    </div>
  );
}

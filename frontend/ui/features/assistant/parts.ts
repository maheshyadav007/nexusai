import type { UIMessage } from "ai";
import type { SourceRef } from "@/ui/client/contracts.generated";
import type { Attached } from "@/ui/shell/things";
import { plainText } from "../../client/plainText";

export interface ToolPart {
  type: string;
  toolCallId: string;
  state: string;
  /** What it acts on, by title, from the backend. */
  title?: string;
  input?: Record<string, unknown>;
  output?: unknown;
  errorText?: string;
}

/** A tool with its own card in the conversation. Everything else folds into the trace. */
export const CARD_TOOLS = new Set(["make_picture", "ask_user", "send_mail", "record_triage", "create_reminders", "create_tasks", "create_categories", "create_schedule", "propose_task", "propose_reminder", "draft_reply", "save_draft", "team_assign", "write_memory"]);

export const toolName = (part: ToolPart) => part.type.slice("tool-".length);

/** The tool call an approval belongs to. A tool that asks about part of its work (adding a skill
 * or a plugin) asks as its call's id plus "#skill" or "#plugin", so the card shows at that call. */
export const approvalCall = (id: string) => id.split("#")[0] ?? id;

/** A tool that said it did nothing: every such answer starts "Not" (Not done, Not allowed…). */
export const saidNotDone = (output: unknown) => typeof output === "string" && output.startsWith("Not ");

// Tools that install a plugin get their own card once they say they did. Asking first, or failing,
// stays in the trace and the approval card as before.
const INSTALL_TOOLS = new Set(["propose_plugin", "create_plugin", "add_plugin_servers"]);
const INSTALLED = /(?:^|\. )Installed plugin (.+?)\. /;
/** The plugin a finished install tool says it installed, if it did. */
export function installedName(part: ToolPart): string | null {
  if (!INSTALL_TOOLS.has(toolName(part)) || part.state !== "output-available") return null;
  const output = typeof part.output === "string" ? part.output : "";
  return INSTALLED.exec(`${output} `)?.[1] ?? null;
}
export const isFinished = (part: ToolPart) => part.state === "output-available" || part.state === "output-denied" || part.state === "output-error";

export type Block = { kind: "text"; text: string; key: string } | { kind: "trace"; steps: (ToolPart | { type: "reasoning"; text: string })[]; key: string } | { kind: "card"; part: ToolPart; key: string };

/** Puts the parts in reading order: work folded into traces, with cards and words between them. */
const REFUSED = /^Not done:/;

export function toBlocks(message: UIMessage, pending: ReadonlySet<string>): Block[] {
  const blocks: Block[] = [];
  const addStep = (step: ToolPart | { type: "reasoning"; text: string }, index: number) => {
    const last = blocks[blocks.length - 1];
    if (last?.kind === "trace") last.steps.push(step);
    else blocks.push({ kind: "trace", steps: [step], key: `trace-${index}` });
  };
  message.parts.forEach((raw, index) => {
    const part = raw as unknown as { type: string; text?: string };
    // Refused, then asked again the right way: only the last try has a card.
    if (REFUSED.test(String((raw as { output?: unknown }).output)) && CARD_TOOLS.has(toolName(raw as unknown as ToolPart)) && message.parts.some((later, at) => at > index && later.type === part.type)) return;
    if (part.type === "text" && part.text) {
      blocks.push({ kind: "text", text: part.text, key: `text-${index}` });
      return;
    }
    const isTool = part.type.startsWith("tool-");
    if (isTool) {
      const tool = raw as unknown as ToolPart;
      // A picture stands for its own result, so its step is listed too.
      if (toolName(tool) === "make_picture") addStep(tool, index);
      // A decision being waited on can't be folded away.
      if (CARD_TOOLS.has(toolName(tool)) || pending.has(tool.toolCallId) || installedName(tool)) {
        blocks.push({ kind: "card", part: tool, key: tool.toolCallId });
        return;
      }
    }
    if (!isTool && part.type !== "reasoning") return;
    const step = isTool ? (raw as unknown as ToolPart) : { type: "reasoning" as const, text: part.text ?? "" };
    addStep(step, index);
  });
  return blocks;
}

/** Whether something on screen already shows it's working. If not, the thinking line has to. */
export function showsItsWork(message: UIMessage | undefined): boolean {
  if (!message || message.role !== "assistant") return false;
  const last = toBlocks(message, new Set()).at(-1);
  if (!last) return false;
  if (last.kind === "trace") return true;
  if (last.kind === "card") return !isFinished(last.part);
  const words = message.parts.filter((part) => part.type === "text").at(-1) as { state?: string } | undefined;
  return words?.state === "streaming";
}

export type Shown = Block | { kind: "results"; parts: ToolPart[]; key: string };

const WITH_OWN_CARD = new Set(["make_picture", "ask_user", "send_mail", "record_triage", "team_assign", "write_memory", "propose_plugin", "create_plugin", "add_plugin_servers"]);

/** Side by side, results of the same kind become one card. What's still being decided stays out. */
export function mergeResults(blocks: readonly Block[], pending: ReadonlyMap<string, unknown>): Shown[] {
  const shown: Shown[] = [];
  for (const block of blocks) {
    const isResult = block.kind === "card" && !WITH_OWN_CARD.has(toolName(block.part)) && !pending.has(block.part.toolCallId) && CARD_TOOLS.has(toolName(block.part));
    if (!isResult) {
      shown.push(block);
      continue;
    }
    const last = shown[shown.length - 1];
    if (last?.kind === "results" && toolName(last.parts[0] as ToolPart) === toolName(block.part)) last.parts.push(block.part);
    else shown.push({ kind: "results", parts: [block.part], key: block.key });
  }
  return shown;
}

/** A source an answer drew on, numbered when it was cited. */
export type MessageSource = SourceRef & { n?: number | null };

export const sourcesOf = (message: UIMessage): MessageSource[] => {
  const part = message.parts.find((item) => item.type === "data-sources") as { data?: { sources?: MessageSource[] } } | undefined;
  return part?.data?.sources ?? [];
};

export const followUpsOf = (message: UIMessage): string[] => {
  const part = message.parts.find((item) => item.type === "data-followups") as { data?: { questions?: string[] } } | undefined;
  return part?.data?.questions ?? [];
};

export const failureOf = (message: UIMessage): string | null => {
  const part = message.parts.find((item) => item.type === "data-error") as { data?: { text?: string } } | undefined;
  return part?.data?.text ?? null;
};

/** A room can fold a settled answer only after every decision and failure is visible. */
export function roomReplyNeedsAttention(message: UIMessage): boolean {
  if (failureOf(message)) return true;
  return message.parts.some((raw) => {
    if (!raw.type.startsWith("tool-")) return false;
    const part = raw as unknown as ToolPart;
    return !isFinished(part) || part.state === "output-error" || part.state === "output-denied" || saidNotDone(part.output);
  });
}

// Numbers mean nothing outside this chat, so copying leaves them behind.
export const textOf = (message: UIMessage) =>
  plainText(message.parts.flatMap((part) => (part.type === "text" ? [part.text] : [])).join("\n\n"));

export interface Versions {
  turns: readonly number[];
  current: number;
}

interface TurnFacts {
  /** What went with the person's message. */
  attached?: readonly Attached[];
  turn?: number;
  feedback?: "up" | "down" | null;
  versions?: Versions | null;
  origin?: string | null;
  thread?: number | null;
  /** On a wake-up's own run: which one. */
  wakeup?: number;
  /** Which agent's card answered: another agent when the person wrote "@handle". */
  agent?: string | null;
  /** What the answer was built from: the agent's file and the plugin it came with. */
  built?: { agent?: string | null; plugin?: string | null; card?: string | null } | null;
}

/** Which turn an answer came from, and how it's been rated and tried again. */
export const factsOf = (message: UIMessage): TurnFacts => (message.metadata as TurnFacts | undefined) ?? {};

export const timeOf = (message: UIMessage): string | null => {
  const metadata = message.metadata as { time?: string | null } | undefined;
  return metadata?.time ?? null;
};

/** A message that opens with quoted lines ("> …"), as one asked about selected text: the quote, then the rest. */
export function splitQuote(text: string): { quote: string | null; rest: string } {
  const lines = text.split("\n");
  let end = 0;
  while (end < lines.length && /^>( |$)/.test(lines[end] ?? "")) end++;
  if (!end) return { quote: null, rest: text };
  return { quote: lines.slice(0, end).map((line) => line.replace(/^> ?/, "")).join("\n"), rest: lines.slice(end).join("\n").trim() };
}

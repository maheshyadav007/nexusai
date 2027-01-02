"use client";

import { useEffect, useRef, useState } from "react";
import { clockText } from "@/ui/client/format";
import { Icon, type IconName } from "@/ui/icons";
import { t, tn, type StringKey } from "@/ui/strings";
import { isFinished, toolName, type ToolPart } from "./parts";
import { Reveal, Swap, Turn } from "@/ui/primitives/Motion";
import { Pressable } from "@/ui/primitives/Pressable";

type Step = ToolPart | { type: "reasoning"; text: string };

const isTool = (step: Step): step is ToolPart => step.type !== "reasoning";

// `chip` is an argument worth reading as it is. What a call names by id comes from the backend, by
// title (`part.title`, `acts_on` in sources.py).
const TOOL_SHOWN: Readonly<Record<string, { label: StringKey; icon: IconName; chip?: string }>> = {
  list_folder: { label: "tool.list_folder", icon: "folder" },
  list_files: { label: "tool.list_folder", icon: "folder" },
  read_file: { label: "tool.read_file", icon: "file" },
  write_file: { label: "tool.write_file", icon: "drafts" },
  edit_file: { label: "tool.edit_file", icon: "drafts" },
  move_file: { label: "tool.move_file", icon: "drafts" },
  delete_file: { label: "tool.delete_file", icon: "trash" },
  remove_file: { label: "tool.delete_file", icon: "trash" },
  run_command: { label: "tool.run_command", icon: "sessions", chip: "command" },
  search_mail: { label: "tool.search_mail", icon: "search", chip: "query" },
  read_thread: { label: "tool.read_thread", icon: "inbox" },
  list_mail: { label: "tool.list_mail", icon: "inbox", chip: "folder" },
  update_mail: { label: "tool.update_mail", icon: "inbox" },
  trash_mail: { label: "tool.trash_mail", icon: "trash" },
  list_drafts: { label: "tool.list_drafts", icon: "drafts" },
  delete_drafts: { label: "tool.delete_drafts", icon: "drafts" },
  remove_drafts: { label: "tool.delete_drafts", icon: "drafts" },
  list_categories: { label: "tool.list_categories", icon: "categories" },
  list_mail_folders: { label: "tool.list_categories", icon: "categories" },
  update_category: { label: "tool.update_category", icon: "categories", chip: "name" },
  delete_categories: { label: "tool.delete_categories", icon: "categories", chip: "names" },
  remove_mail_folders: { label: "tool.delete_categories", icon: "categories", chip: "names" },
  merge_categories: { label: "tool.merge_categories", icon: "categories", chip: "into" },
  reorder_categories: { label: "tool.reorder_categories", icon: "categories" },
  list_rules: { label: "tool.list_rules", icon: "categories" },
  save_rule: { label: "tool.save_rule", icon: "categories", chip: "name" },
  delete_rules: { label: "tool.delete_rules", icon: "categories", chip: "names" },
  remove_rules: { label: "tool.delete_rules", icon: "categories", chip: "names" },
  search_documents: { label: "tool.search_documents", icon: "documents", chip: "query" },
  list_documents: { label: "tool.list_documents", icon: "documents" },
  read_document: { label: "tool.read_document", icon: "documents" },
  update_documents: { label: "tool.update_documents", icon: "documents" },
  delete_documents: { label: "tool.delete_documents", icon: "documents" },
  remove_documents: { label: "tool.delete_documents", icon: "documents" },
  read_database: { label: "tool.read_database", icon: "search", chip: "sql" },
  list_tasks: { label: "tool.list_tasks", icon: "tasks" },
  update_tasks: { label: "tool.update_tasks", icon: "tasks" },
  delete_tasks: { label: "tool.delete_tasks", icon: "tasks" },
  remove_tasks: { label: "tool.delete_tasks", icon: "tasks" },
  pin_todos: { label: "tool.pin_todos", icon: "roomPin", chip: "name" },
  list_reminders: { label: "tool.list_reminders", icon: "reminders" },
  update_reminders: { label: "tool.update_reminders", icon: "reminders" },
  delete_reminders: { label: "tool.delete_reminders", icon: "reminders" },
  remove_reminders: { label: "tool.delete_reminders", icon: "reminders" },
  list_schedules: { label: "tool.list_schedules", icon: "schedules" },
  list_routines: { label: "tool.list_schedules", icon: "schedules" },
  update_schedule: { label: "tool.update_schedule", icon: "schedules", chip: "name" },
  update_routine: { label: "tool.update_schedule", icon: "schedules", chip: "name" },
  run_schedule: { label: "tool.run_schedule", icon: "schedules" },
  run_routine: { label: "tool.run_schedule", icon: "schedules" },
  remove_schedules: { label: "tool.remove_schedules", icon: "schedules" },
  remove_routines: { label: "tool.remove_schedules", icon: "schedules" },
  read_memory: { label: "tool.list_memory", icon: "memory" },
  update_memory: { label: "tool.update_memory", icon: "memory", chip: "path" },
  forget_memory: { label: "tool.forget_memory", icon: "memory", chip: "paths" },
  forget: { label: "tool.forget_memory", icon: "memory", chip: "paths" },
  list_panels: { label: "tool.list_panels", icon: "panels" },
  save_panel: { label: "tool.save_panel", icon: "panels", chip: "title" },
  remove_panels: { label: "tool.remove_panels", icon: "panels" },
  post_to_agents: { label: "tool.post_to_agents", icon: "channel", chip: "topic" },
  read_agent_messages: { label: "tool.read_agent_messages", icon: "channel" },
  team_roster: { label: "tool.team_roster", icon: "agent" },
  team_inbox: { label: "tool.team_inbox", icon: "channel" },
  team_message: { label: "tool.team_message", icon: "channel", chip: "kind" },
  team_close: { label: "tool.team_close", icon: "channel", chip: "action" },
  remember: { label: "tool.remember", icon: "memory" },
  write_memory: { label: "tool.remember", icon: "memory", chip: "text" },
  find_tools: { label: "tool.find_tools", icon: "search", chip: "query" },
  make_picture: { label: "tool.make_picture", icon: "fileImage" },
  save_personal_prompt: { label: "tool.save_personal_prompt", icon: "memory", chip: "name" },
  recommend_priority: { label: "tool.recommend_priority", icon: "priority", chip: "category" },
  fold_suggested_categories: { label: "tool.fold_suggested_categories", icon: "categories", chip: "keep" },
  suggest: { label: "tool.suggest", icon: "channel" },
  tell: { label: "tool.tell", icon: "channel" },
  read_plate: { label: "tool.read_plate", icon: "tasks" },
  list_open_work: { label: "tool.read_plate", icon: "tasks" },
  open_item: { label: "tool.open_item", icon: "today" },
  read_item: { label: "tool.open_item", icon: "today" },
  find_matters: { label: "tool.find_matters", icon: "today", chip: "words" },
  search_matters: { label: "tool.find_matters", icon: "today", chip: "words" },
  update_brief: { label: "tool.update_brief", icon: "thinking" },
  notify_person: { label: "tool.notify_person", icon: "notifications" },
};

/** A value or a count, so a long list in a tool's input stays one short chip. */
const chipText = (value: unknown) => (Array.isArray(value) ? tn("tool.items", value.length) : String(value));

/** How far a task is after Posty wrote its plan, as it was saved: "1 of 3 steps done". What Posty
 *  asked for can differ, when a step still waits for someone. */
export const planSaved = (output: unknown) => (typeof output === "string" ? /saved: (\d+ of \d+ steps done)/i.exec(output)?.[1] : undefined);

const asText = (value: unknown) => (typeof value === "string" ? value : JSON.stringify(value, null, 2));

/** How a tool call reads in the trace. */
function toolStep(name: string, input?: Readonly<Record<string, unknown>> | null, title?: string): { label: string; icon: IconName; chip: string | null } {
  const shown = TOOL_SHOWN[name];
  const chip = title ?? (shown?.chip ? input?.[shown.chip] : undefined);
  return {
    label: shown ? t(shown.label) : name.replaceAll("_", " "),
    icon: shown?.icon ?? "customize",
    chip: chip === undefined || chip === null || chip === "" ? null : chipText(chip),
  };
}

/** What an agent is doing, while it does it: "Searching mail". A connector's tool has no words of
 *  its own, so it's simply working. */
export function stepNow(name: string): string {
  if (name === "team_assign") return t("toolNow.team_assign");
  const label = TOOL_SHOWN[name]?.label;
  return label ? t(label.replace(/^tool\./, "toolNow.") as StringKey) : t("work.working");
}

const stepLabel = (part: ToolPart) => toolStep(toolName(part)).label;

/** Seconds since it started, ticking while it runs. */
function useElapsed(running: boolean) {
  const began = useRef(Date.now());
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [running]);
  return Math.max(0, Math.round((now - began.current) / 1000));
}

function ToolRow({ part }: { part: ToolPart }) {
  const [open, setOpen] = useState(false);
  const { label, icon, chip } = toolStep(toolName(part), part.input, part.title ?? (toolName(part) === "update_plan" ? planSaved(part.output) : undefined));
  const failed = part.state === "output-error";
  const denied = part.state === "output-denied";
  return (
    <li data-testid="tool-call">
      <Pressable aria-expanded={open} onClick={() => setOpen((current) => !current)} className="focus-ring group flex w-full items-center gap-2 rounded-sm py-1 text-left text-md text-ink-secondary transition-colors duration-fast hover:text-ink-primary">
        <Icon name={failed ? "error" : icon} className={`h-3 w-3 shrink-0 ${failed ? "text-status-danger" : "text-ink-muted"}`} />
        <span className="shrink-0">{label}</span>
        {chip ? <span className="min-w-0 truncate rounded-sm bg-surface-sunken px-1 font-mono text-sm text-ink-muted">{chip}</span> : null}
        {denied ? <span className="shrink-0 text-sm text-ink-muted">{t("tools.state.denied")}</span> : null}
        {!isFinished(part) ? <span className="h-1 w-1 shrink-0 animate-working rounded-full bg-agent-running motion-reduce:animate-none" /> : null}
      </Pressable>
      <Reveal open={open}>
            <div className="mb-2 mt-1 flex flex-col gap-2">
              {part.input && Object.keys(part.input).length ? <pre className="max-h-popover overflow-auto whitespace-pre-wrap break-words rounded-md bg-surface-sunken p-2 font-mono text-sm text-ink-secondary">{asText(part.input)}</pre> : null}
              {part.output !== undefined ? <pre data-testid="tool-output" className="max-h-popover overflow-auto whitespace-pre-wrap break-words rounded-md bg-surface-sunken p-2 font-mono text-sm text-ink-secondary">{asText(part.output)}</pre> : null}
              {part.errorText ? <p className="text-sm text-status-danger">{part.errorText}</p> : null}
            </div>
          </Reveal>
    </li>
  );
}

/** How the agent got to its answer: one quiet line, which opens into each step it took. */
export function ThinkingTrace({ steps, running }: { steps: readonly Step[]; running: boolean }) {
  const [open, setOpen] = useState(false);
  const began = useRef(Date.now());
  const [seconds, setSeconds] = useState<number | null>(null);
  useEffect(() => {
    if (running) return () => setSeconds(Math.max(1, Math.round((Date.now() - began.current) / 1000)));
    return undefined;
  }, [running]);
  const tools = steps.filter(isTool);
  const active = running && tools.some((part) => !isFinished(part));
  const current = [...tools].reverse().find((part) => !isFinished(part));
  const summary = seconds ? t("chat.thoughtFor", { seconds }) : t("chat.thought");
  const elapsed = useElapsed(running);
  return (
    <div data-testid="thinking">
      <Pressable aria-expanded={open} onClick={() => setOpen((value) => !value)} className="focus-ring flex items-center gap-2 rounded-sm py-1 text-md text-ink-muted transition-colors duration-fast hover:text-ink-primary">
        <Icon name="thinking" className={`h-4 w-4 shrink-0 ${running ? "animate-working text-agent-running motion-reduce:animate-none" : ""}`} />
        <Swap value={running ? (current ? stepLabel(current) : t("chat.thinking")) : summary}>{running ? (current ? stepLabel(current) : t("chat.thinking")) : summary}</Swap>
        {running ? (
          <span data-testid="thinking-clock" className="text-sm tabular-nums text-ink-faint">{tools.length ? `${tn("chat.steps", tools.length)} · ` : ""}{clockText(elapsed)}</span>
        ) : tools.length && !active ? <span className="text-sm tabular-nums text-ink-faint">{tn("chat.steps", tools.length)}</span> : null}
        <Turn open={open}>
          <Icon name="chevronRight" className="h-3 w-3" />
        </Turn>
      </Pressable>
      <Reveal open={open}>
            <ul className="ml-2 mt-1 flex flex-col border-l border-line-subtle pl-3">
              {steps.map((step, index) =>
                isTool(step) ? (
                  <ToolRow key={step.toolCallId} part={step} />
                ) : (
                  <li key={index} className="whitespace-pre-wrap py-1 text-md text-ink-muted">
                    {step.text}
                  </li>
                ),
              )}
            </ul>
          </Reveal>
    </div>
  );
}

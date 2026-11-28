"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { ApiRequestError } from "@/ui/client/api";
import type { ToolApproval } from "@/ui/client/contracts.generated";
import { useDateOnly, useDateTime } from "@/ui/client/format";
import { useDecideApproval, useDecideApprovals } from "@/ui/client/sessions";
import { Icon, type IconName } from "@/ui/icons";
import { Badge } from "@/ui/primitives/Badge";
import { Button } from "@/ui/primitives/Button";
import { Checkbox, ChoiceMark } from "@/ui/primitives/Checkbox";
import { TextView } from "@/ui/primitives/TextView";
import { Rise } from "@/ui/primitives/Motion";
import { BareInput, Pressable } from "@/ui/primitives/Pressable";
import { t, tn, type StringKey } from "@/ui/strings";
import { ApprovalPreviewView } from "@/ui/shell/ApprovalPreviewView";
import { useAgentCards, useMatter, useReminders, useRemoveReminder, useRemoveTask, useSaveReminder, useSaveTask, useTasks } from "@/ui/client/work";
import { Mascot } from "@/ui/primitives/Mascot";
import { isFinished, toolName, type ToolPart } from "./parts";
import { learnedGroups, nextBy } from "./triage";
import { answerOf, answeredCount, joinAnswers, type AskedQuestion } from "./questions";
import { SourceChip } from "@/ui/features/sources/SourceChip";
import { mailSource } from "@/ui/features/sources/kinds";

export function Shell({ children, testid }: { children: ReactNode; testid?: string }) {
  return (
    <Rise as="section" data-testid={testid} className="flex flex-col gap-3 rounded-lg border border-accent-default bg-surface-raised p-4 shadow-raised">
      {children}
    </Rise>
  );
}

/**
 * Questions the way Claude and ChatGPT ask them (TODO 4d): one card, a tab for each, pick one or
 * any with a line on what each means, room to say something else, Back and Next, and a review
 * before every answer goes at once. One question is the same card without the steps.
 */
export function QuestionCard({ questions, asker, about, onAnswer, onSkip, pending, error }: { questions: readonly AskedQuestion[]; asker?: string; about?: string; onAnswer: (answer: string) => void; onSkip?: () => void; pending?: boolean; error?: string | null }) {
  const many = questions.length > 1;
  const [step, setStep] = useState(0);
  const [picked, setPicked] = useState<readonly (readonly string[])[]>(() => questions.map(() => []));
  const [other, setOther] = useState<readonly string[]>(() => questions.map(() => ""));
  const reviewing = many && step === questions.length;
  const answers = questions.map((_, index) => answerOf(picked[index] ?? [], other[index] ?? ""));
  const current = questions[step];
  const set = <T,>(list: readonly T[], index: number, value: T) => list.map((item, at) => (at === index ? value : item));
  const next = () => setStep((value) => Math.min(value + 1, many ? questions.length : 0));
  const send = () => onAnswer(many ? joinAnswers(questions, answers) : answers[0] ?? "");
  const choose = (option: string) => {
    if (!current) return;
    if (current.multiple) {
      const mine = picked[step] ?? [];
      setPicked(set(picked, step, mine.includes(option) ? mine.filter((item) => item !== option) : [...mine, option]));
      return;
    }
    setPicked(set(picked, step, [option]));
    // One pick is the answer: on to the next question, or straight back with only one.
    if (!many) onAnswer(option);
    else next();
  };
  return (
    <Shell testid="question-card">
      {many || asker ? (
        <div className="flex items-center justify-between gap-3 text-sm text-ink-muted">
          <span>{[asker ? tn("chat.question.asks", questions.length, { agent: asker }) : null, many ? about : null].filter(Boolean).join(" · ")}</span>
          {many ? <span className="tabular-nums">{reviewing ? t("chat.question.allDone") : t("chat.question.of", { at: step + 1, count: questions.length })}</span> : null}
        </div>
      ) : null}
      {many ? (
        <div role="tablist" aria-label={t("chat.question.steps")} className="flex flex-wrap gap-1">
          {[...questions.map((item, index) => item.header || t("chat.question.number", { at: index + 1 })), t("chat.question.review")].map((label, index) => {
            const on = index === step;
            const done = index < questions.length && Boolean(answers[index]);
            return (
              <Pressable key={label + index} role="tab" aria-selected={on} onClick={() => setStep(index)} className={`focus-ring inline-flex items-center gap-1 rounded-md px-2 py-1 text-sm transition-colors duration-fast ${on ? "bg-selected font-medium text-ink-primary" : done ? "text-ink-secondary hover:bg-hover" : "text-ink-muted hover:bg-hover"}`}>
                {done ? <Icon name="check" className="h-3 w-3 text-status-success" /> : index < questions.length ? <span className="tabular-nums">{index + 1}</span> : null}
                {label}
              </Pressable>
            );
          })}
        </div>
      ) : null}
      {reviewing ? (
        <div className="flex flex-col">
          <p className="pb-2 text-md text-ink-primary">{t("chat.question.yourAnswers")}</p>
          {questions.map((item, index) => (
            <div key={item.question} className="flex items-center justify-between gap-3 border-t border-line-subtle py-2">
              <span className="flex min-w-0 flex-col gap-1">
                <span className="text-sm text-ink-muted">{item.question}</span>
                <span className={`text-md ${answers[index] ? "text-ink-primary" : "text-ink-muted"}`}>{answers[index] || t("chat.question.skipped")}</span>
              </span>
              <Button variant="quiet" onClick={() => setStep(index)}>{t("chat.question.change")}</Button>
            </div>
          ))}
        </div>
      ) : current ? (
        <form
          className="flex flex-col gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (many) next();
            else if (answers[0]) send();
          }}
        >
          <p className="text-md font-medium text-ink-primary">{current.question}</p>
          {current.options.length ? <p className="text-sm text-ink-muted">{t(current.multiple ? "chat.question.pickAny" : "chat.question.pickOne")}</p> : null}
          {current.options.length ? (
            <div role={current.multiple ? "group" : "radiogroup"} aria-label={current.question} className="flex flex-col gap-1">
              {current.options.map((option, index) => {
                const on = (picked[step] ?? []).includes(option);
                const detail = current.details?.[index];
                return (
                  <Pressable key={option} type="button" role={current.multiple ? "checkbox" : "radio"} aria-checked={on} disabled={pending} onClick={() => choose(option)} className={`focus-ring flex w-full items-start gap-3 rounded-md border p-2 text-left text-md text-ink-primary transition-colors duration-fast disabled:opacity-60 ${on ? "border-transparent bg-selected" : "border-line-subtle hover:bg-hover"}`}>
                    <span className="mt-1"><ChoiceMark multiple={current.multiple} checked={on} /></span>
                    <span className="flex min-w-0 flex-col gap-px">
                      <span className={on ? "font-medium" : ""}>{option}</span>
                      {detail ? <span className="text-sm text-ink-secondary">{detail}</span> : null}
                    </span>
                  </Pressable>
                );
              })}
            </div>
          ) : null}
          <BareInput
            aria-label={t(current.options.length ? "chat.question.other" : "chat.question.answer")}
            placeholder={t(current.options.length ? "chat.question.other" : "chat.question.answer")}
            value={other[step] ?? ""}
            disabled={pending}
            onChange={(event) => setOther(set(other, step, event.target.value))}
            className="focus-ring w-full rounded-md border border-line-subtle bg-surface-page p-2 text-md text-ink-primary transition-colors duration-fast placeholder:text-ink-muted focus:border-line-strong"
          />
          {/* Enter in the box goes on; the buttons below do the rest. */}
          <Pressable type="submit" hidden />
        </form>
      ) : null}
      {error ? <p role="alert" className="text-sm text-status-danger">{error}</p> : null}
      <div className="flex items-center gap-2 border-t border-line-subtle pt-3">
        {many && !reviewing ? (
          <Button variant="quiet" disabled={pending} onClick={() => { setPicked(set(picked, step, [])); setOther(set(other, step, "")); next(); }}>{t("chat.question.skipOne")}</Button>
        ) : !many && onSkip ? (
          <Button variant="quiet" disabled={pending} onClick={onSkip}>{t("channel.skip")}</Button>
        ) : null}
        <span className="flex-1" />
        {many && step > 0 ? <Button disabled={pending} onClick={() => setStep(step - 1)}>{t("chat.question.back")}</Button> : null}
        {many && !reviewing ? (
          <Button variant="primary" disabled={pending} onClick={next}>{t(step === questions.length - 1 ? "chat.question.toReview" : "chat.question.next")}</Button>
        ) : (
          <Button variant="primary" loading={pending ?? false} disabled={many ? answers.every((item) => !item) : !answers[0]} onClick={send}>{t(many ? "chat.question.send" : "chat.question.continue")}</Button>
        )}
      </div>
    </Shell>
  );
}

/** Answered: one line with the question and the answer; several open on a click to show each. */
export function AnsweredQuestion({ question, answer }: { question: string; answer: string | null }) {
  const [open, setOpen] = useState(false);
  const lines = (answer ?? "").split("\n").filter(Boolean);
  const several = lines.length > 1;
  return (
    <div data-testid="answered-question" className="flex flex-col gap-1 rounded-md bg-surface-sunken px-3 py-2 text-md">
      <Pressable aria-expanded={several ? open : undefined} disabled={!several} onClick={() => setOpen(!open)} className="focus-ring flex w-full items-center gap-2 rounded-sm text-left">
        <Icon name="check" className="h-3 w-3 shrink-0 text-status-success" />
        <span className="min-w-0 truncate text-ink-secondary">{question}</span>
        <span className="shrink-0 text-ink-muted">→</span>
        <span className="min-w-0 truncate font-medium text-ink-primary">{several ? tn("chat.question.answered", answeredCount(lines)) : answer ?? t("chat.question.skipped")}</span>
        {several ? <Icon name={open ? "chevronDown" : "chevronRight"} className="ml-auto h-3 w-3 shrink-0 text-ink-muted" /> : null}
      </Pressable>
      {several && open ? <ul className="flex flex-col gap-1 pl-5 text-sm text-ink-secondary">{lines.map((line) => <li key={line}>{line}</li>)}</ul> : null}
    </div>
  );
}

function Decisions({ approval, allow, deny }: { approval: ToolApproval; allow: string; deny: string }) {
  const decide = useDecideApproval();
  const refused = decide.error instanceof ApiRequestError ? decide.error.detail.message : null;
  return (
    <>
      {refused ? <p role="alert" className="text-sm text-status-danger">{refused}</p> : null}
      <div className="flex flex-wrap items-center justify-end gap-2">
        <Button variant="quiet" disabled={decide.isPending} onClick={() => decide.mutate({ id: approval.id, choice: "deny" })}>
          {deny}
        </Button>
        {approval.can_remember ? (
          <Button disabled={decide.isPending} onClick={() => decide.mutate({ id: approval.id, choice: "session" })}>
            {t("approvals.session")}
          </Button>
        ) : null}
        <Button variant="primary" loading={decide.isPending} onClick={() => decide.mutate({ id: approval.id, choice: "once" })}>
          {allow}
        </Button>
      </div>
    </>
  );
}

/** The agent wants to do something that needs a yes. */
export function ApprovalCard({ approval }: { approval: ToolApproval }) {
  return (
    <Shell testid="approval">
      <ApprovalPreviewView approval={approval} />
      <Decisions approval={approval} allow={t("approvals.once")} deny={t("approvals.deny")} />
    </Shell>
  );
}

/** Many requests to use one tool, as one decision. Untick any that shouldn't happen. */
export function ApprovalGroupCard({ approvals }: { approvals: readonly ToolApproval[] }) {
  const decide = useDecideApprovals();
  const [left, setLeft] = useState<ReadonlySet<number>>(new Set());
  const first = approvals[0];
  if (!first) return null;
  if (approvals.length === 1) return <ApprovalCard approval={first} />;
  const allowed = approvals.filter((item) => !left.has(item.id)).map((item) => item.id);
  const declined = approvals.filter((item) => left.has(item.id)).map((item) => item.id);
  const refused = decide.error instanceof ApiRequestError ? decide.error.detail.message : null;
  return (
    <Shell testid="approval-group">
      <div className="flex flex-col gap-1">
        <p className="text-md font-medium text-ink-primary">{tn("approvals.group", approvals.length, { label: first.tool_label ?? first.tool })}</p>
        <p className="text-sm text-ink-muted">{first.reason}</p>
      </div>
      <ul aria-label={first.tool_label ?? first.tool} className="flex max-h-popover flex-col gap-1 overflow-y-auto rounded-md bg-surface-sunken p-2">
        {approvals.map((item) => (
          <li key={item.id}>
            <Checkbox
              label={item.summary}
              checked={!left.has(item.id)}
              onChange={(on) =>
                setLeft((current) => {
                  const next = new Set(current);
                  if (on) next.delete(item.id);
                  else next.add(item.id);
                  return next;
                })
              }
            />
            {/* What's being agreed to, in its own words, beside the box that agrees to it. */}
            {item.detail && item.tool === "save_personal_prompt" ? <div className="mt-1 pl-6"><TextView title={item.summary} text={item.detail} /></div> : null}
          </li>
        ))}
      </ul>
      {refused ? <p role="alert" className="text-sm text-status-danger">{refused}</p> : null}
      <div className="flex flex-wrap items-center justify-end gap-2">
        <Button variant="quiet" disabled={decide.isPending} onClick={() => decide.mutate({ deny: approvals.map((item) => item.id) })}>
          {t("approvals.denyAll")}
        </Button>
        {first.can_remember ? (
          <Button disabled={decide.isPending || !allowed.length} onClick={() => decide.mutate({ allow: allowed, deny: declined, remember: true })}>
            {t("approvals.session")}
          </Button>
        ) : null}
        <Button variant="primary" loading={decide.isPending} disabled={!allowed.length} onClick={() => decide.mutate({ allow: allowed, deny: declined })}>
          {t("approvals.allowCount", { count: allowed.length })}
        </Button>
      </div>
    </Shell>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex gap-3 text-md">
      <dt className="w-7 shrink-0 text-ink-muted">{label}</dt>
      <dd className="min-w-0 break-words text-ink-primary">{value}</dd>
    </div>
  );
}

/** A mail about to go, or that went: it reads like a mail, because that's what's being decided. */
export function MailCard({ part, approval }: { part: ToolPart; approval?: ToolApproval | undefined }) {
  const input = part.input ?? {};
  const to = Array.isArray(input.to) ? input.to.join(", ") : "";
  const cc = Array.isArray(input.cc) ? input.cc.join(", ") : "";
  const sent = part.state === "output-available" && part.output === "Sent.";
  const stopped = part.state === "output-denied" || (part.state === "output-available" && !sent);
  // The backend lists each recipient and link on the approval. New people, other domains and links
  // are what mail someone else wrote could have slipped in, so they're shown before Send.
  const checks = approval ? approval.detail.split("\n").filter((line) => line.startsWith("- ") && /NEW|outside|https?:\/\//.test(line)).map((line) => line.slice(2)) : [];
  return (
    <Shell testid="mail-card">
      <dl className="flex flex-col gap-1 border-b border-line-subtle pb-2">
        <Field label={t("mail.to")} value={to} />
        {cc ? <Field label={t("mail.cc")} value={cc} /> : null}
        <Field label={t("mail.subject")} value={String(input.subject ?? "")} />
      </dl>
      <p className="max-h-popover overflow-y-auto whitespace-pre-wrap break-words text-md text-ink-primary">{String(input.body ?? "")}</p>
      {checks.length ? (
        <div data-testid="send-checks" className="flex flex-col gap-1 rounded-md bg-surface-sunken p-2 text-sm">
          <p className="font-medium text-status-warning">{t("chat.mail.check")}</p>
          <ul className="flex flex-col gap-px text-ink-primary">
            {checks.map((line) => <li key={line} className="break-words">{line}</li>)}
          </ul>
        </div>
      ) : null}
      {approval ? <Decisions approval={approval} allow={t("chat.mail.send")} deny={t("chat.mail.dontSend")} /> : null}
      {sent ? (
        <p className="flex items-center gap-2 text-sm text-status-success">
          <Icon name="check" className="h-3 w-3" />
          {t("chat.mail.sent")}
        </p>
      ) : null}
      {stopped ? <p className="text-sm text-ink-muted">{part.state === "output-denied" ? t("chat.mail.notSent") : String(part.output)}</p> : null}
    </Shell>
  );
}

/** What the Mail agent decided about a conversation, and why. */
type TriageItem = Record<string, unknown>;
const list = (value: unknown): TriageItem[] => (Array.isArray(value) ? (value.filter((item) => item && typeof item === "object") as TriageItem[]) : []);
const text = (value: unknown): string => (typeof value === "string" ? value : "");
const words = (value: unknown): string[] => (Array.isArray(value) ? value.filter((item): item is string => typeof item === "string" && item.trim() !== "") : []);

function TriageRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-ink-muted sm:col-span-1">{label}</dt>
      <dd className="mb-2 min-w-0 break-words text-ink-primary sm:col-span-3 sm:mb-0">{children}</dd>
    </>
  );
}

/** A suggestion the Mail agent saved, kept or dismissed here. Found by its title on this email. */
function Suggestion({ kind, title, detail, thread }: { kind: "task" | "reminder"; title: string; detail: string; thread: number | null | undefined }) {
  const tasks = useTasks(false);
  const reminders = useReminders();
  const saveTask = useSaveTask();
  const removeTask = useRemoveTask();
  const saveReminder = useSaveReminder();
  const removeReminder = useRemoveReminder();
  const task = kind === "task" ? (tasks.data?.tasks ?? []).find((item) => item.title === title && item.thread === thread) : undefined;
  const reminder = kind === "reminder" ? (reminders.data?.reminders ?? []).find((item) => item.title === title && item.thread === thread) : undefined;
  const item = task ?? reminder;
  const pending = Boolean(item?.proposed);
  const keep = () => {
    if (task) saveTask.mutate({ id: task.id, title: task.title, notes: task.notes, status: task.status, due: task.due ?? null, thread: task.thread ?? null, proposed: false });
    if (reminder) saveReminder.mutate({ id: reminder.id, title: reminder.title, when: reminder.when, repeat: reminder.repeat, thread: reminder.thread ?? null, task: reminder.task ?? null, proposed: false, every_minutes: reminder.every_minutes ?? null, days: reminder.days ?? null, window_start: reminder.window_start ?? null, window_end: reminder.window_end ?? null, until: reminder.until ?? null });
  };
  const dismiss = () => {
    if (task) removeTask.mutate(task.id);
    if (reminder) removeReminder.mutate(reminder.id);
  };
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <span className="min-w-0 break-words text-md text-ink-primary">
        {t(kind === "task" ? "chat.triage.task" : "chat.triage.reminder", { title })}
        {detail ? <span className="text-ink-muted"> · {detail}</span> : null}
      </span>
      {pending ? (
        <span className="flex shrink-0 items-center gap-1">
          <Button variant="quiet" onClick={dismiss}>{t("tasks.dismiss")}</Button>
          <Button variant="primary" onClick={keep}>{t("tasks.keep")}</Button>
        </span>
      ) : item ? (
        <span className="flex shrink-0 items-center gap-1 text-sm text-ink-secondary"><Icon name="check" className="h-3 w-3 text-status-success" />{t("chat.triage.kept")}</span>
      ) : null}
    </div>
  );
}

const STATUS_DOT: Readonly<Record<string, string>> = { waiting_on_you: "bg-accent-default", waiting_on_others: "bg-ink-muted", resolved: "bg-status-success", fyi: "bg-line-strong" };

/** A matter named by its title, linked to it. */
function MatterLink({ id }: { id: number }) {
  const matter = useMatter(id);
  return (
    <Link className="focus-ring rounded-sm text-accent-default underline hover:text-accent-hover" href={`/today?view=matters&matter=${id}`}>
      {matter.data?.matter.title ?? t("chat.triage.openMatter")}
    </Link>
  );
}

/** A grouped learning run on past mail: one quiet line, not a card per group. */
function LearnedLine({ count }: { count: number }) {
  return (
    <div data-testid="learned-line" className="flex flex-wrap items-center gap-2 text-sm text-ink-secondary">
      <span aria-hidden className="h-2 w-2 shrink-0 rounded-full bg-ink-muted" />
      <span>{tn("chat.triage.learnedGroups", count)}</span>
      <span aria-hidden className="text-ink-muted">·</span>
      <Link className="focus-ring rounded-sm text-accent-default underline hover:text-accent-hover" href="/agent/memory">{t("chat.triage.seeLearned")}</Link>
    </div>
  );
}

/** Everything the Mail agent recorded about one email, readable at a glance: one line with the
 * status and when, its folder and importance; the summary and why; then labelled rows only for
 * what's set. What it only suggests sits apart, and nothing happens until it's kept. */
export function TriageCard({ part, thread }: { part: ToolPart; thread: number | null | undefined }) {
  const input = part.input ?? {};
  const day = useDateOnly();
  const moment = useDateTime();
  const groups = learnedGroups(input);
  if (groups) return <LearnedLine count={groups} />;
  const category = text(input.category);
  const smart = words(input.smart_folders);
  const importance = ["low", "normal", "high"].includes(String(input.importance)) ? String(input.importance) : "normal";
  const status = text(input.status) || "fyi";
  const deadlines = list(input.deadlines);
  const tasks = list(input.tasks).filter((item) => text(item.title));
  const reminders = list(input.reminders).filter((item) => text(item.title));
  const draft = text(input.draft);
  const learned = words(input.learned);
  const finished = words(input.finished);
  const facts = words(input.facts);
  const action = text(input.suggested_action);
  const matter = typeof input.matter === "number" ? input.matter : null;
  const unsure = input.confidence === "low" ? text(input.review_reason) : "";
  const todo = nextBy(input);
  const doing = todo ? (todo.by ? t("chat.triage.nextBy", { next: t(`chat.triage.next.${todo.next}` as StringKey), date: day(todo.by) }) : t(`chat.triage.next.${todo.next}` as StringKey)) : "";
  const hasRows = deadlines.length > 0 || Boolean(text(input.follow_up_on)) || matter !== null || finished.length > 0 || facts.length > 0 || Boolean(action);
  return (
    <Shell testid="triage-card">
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-ink-secondary">
        <span aria-hidden className={`h-2 w-2 shrink-0 rounded-full ${STATUS_DOT[status] ?? "bg-line-strong"}`} />
        <span className="font-medium text-ink-primary">{t(`chat.triage.status.${status}` as StringKey)}</span>
        {[doing, category || t("chat.triage.notFiled"), ...smart.map((name) => `# ${name}`), t(`chat.triage.importance.${importance}` as StringKey), input.notify === true ? t("chat.triage.notify") : ""]
          .filter(Boolean)
          .map((item, index) => (
            <span key={index} className="flex items-center gap-2">
              <span aria-hidden className="text-ink-muted">·</span>
              {item}
            </span>
          ))}
      </p>
      {input.summary ? <p className="break-words text-md text-ink-primary">{String(input.summary)}</p> : null}
      {input.reason ? <p className="break-words text-sm text-ink-muted">{t("chat.triage.why", { reason: String(input.reason) })}</p> : null}
      {unsure ? <p className="text-sm text-status-warning">{t("chat.triage.unsure", { why: unsure })}</p> : null}
      {hasRows ? (
        <dl className="grid grid-cols-1 gap-x-4 gap-y-1 border-t border-line-subtle pt-3 text-md sm:grid-cols-4 sm:gap-y-2">
          {deadlines.map((item, index) => <TriageRow key={`d${index}`} label={t("chat.triage.deadline")}>{[text(item.what), text(item.due) ? day(text(item.due)) : ""].filter(Boolean).join(" · ")}</TriageRow>)}
          {text(input.follow_up_on) ? <TriageRow label={t("chat.triage.followUp")}>{day(text(input.follow_up_on))}</TriageRow> : null}
          {matter !== null ? <TriageRow label={t("chat.triage.matter")}><MatterLink id={matter} /></TriageRow> : null}
          {action ? <TriageRow label={t("chat.triage.nextStep")}>{action}</TriageRow> : null}
          {facts.length ? <TriageRow label={t("chat.triage.facts")}>{facts.join(" · ")}</TriageRow> : null}
          {finished.map((line, index) => <TriageRow key={`f${index}`} label={t("chat.triage.finished")}>{line}</TriageRow>)}
        </dl>
      ) : null}
      {tasks.length || reminders.length || draft ? (
        <div aria-label={t("chat.triage.suggested")} className="flex flex-col gap-2 border-t border-line-subtle pt-3">
          <span className="text-sm text-ink-muted">{t("chat.triage.suggested")}</span>
          {tasks.map((item, index) => <Suggestion key={`t${index}`} kind="task" title={text(item.title)} detail={text(item.due) ? day(text(item.due)) : ""} thread={thread} />)}
          {reminders.map((item, index) => <Suggestion key={`r${index}`} kind="reminder" title={text(item.title)} detail={text(item.when) ? moment(text(item.when)) : ""} thread={thread} />)}
          {draft ? (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="flex min-w-0 flex-col gap-1">
                <span className="text-md text-ink-primary">{t("chat.triage.draft")}</span>
                <span className="line-clamp-2 break-words text-sm text-ink-muted">{draft}</span>
              </span>
              <Link className="focus-ring shrink-0 rounded-sm text-md text-accent-default hover:text-accent-hover" href="/mail/drafts">{t("chat.triage.openDraft")}</Link>
            </div>
          ) : null}
        </div>
      ) : null}
      {text(input.question) ? (
        <div className="flex flex-col gap-1 rounded-md border border-line-strong p-3">
          <span className="text-sm font-medium text-ink-secondary">{t("chat.triage.question")}</span>
          <span className="break-words text-md text-ink-primary">{text(input.question)}</span>
        </div>
      ) : null}
      {learned.map((fact, index) => <p key={`l${index}`} className="break-words text-sm text-ink-muted">{t("chat.triage.learned", { fact })}</p>)}
      {!isFinished(part) ? <p className="text-sm text-ink-muted">{t("chat.result.working")}</p> : null}
      {thread ? <div><SourceChip source={mailSource(Number(thread))} label={t("chat.result.openMail")} /></div> : null}
    </Shell>
  );
}

/** Work handed to another agent, shown in the conversation with who it went to and what came back. */

const RESULT: Readonly<Record<string, { icon: IconName; href: string; open: Parameters<typeof t>[0] }>> = {
  create_tasks: { icon: "tasks", href: "/planner/tasks", open: "chat.result.openTasks" },
  propose_task: { icon: "tasks", href: "/planner/tasks", open: "chat.result.openTasks" },
  create_reminders: { icon: "reminders", href: "/planner/reminders", open: "chat.result.openReminders" },
  propose_reminder: { icon: "reminders", href: "/planner/reminders", open: "chat.result.openReminders" },
  create_categories: { icon: "categories", href: "/settings?section=categories", open: "chat.result.openCategories" },
  create_schedule: { icon: "schedules", href: "/agent/schedules", open: "chat.result.openAgents" },
  draft_reply: { icon: "drafts", href: "/mail/drafts", open: "chat.result.openDrafts" },
  save_draft: { icon: "drafts", href: "/mail/drafts", open: "chat.result.openDrafts" },
};

/** Tools take a list or one item. Either way it's shown as the things that were made. */
function itemsOf(part: ToolPart): Record<string, unknown>[] {
  const input = part.input ?? {};
  const list = input.tasks ?? input.reminders ?? input.categories;
  return Array.isArray(list) ? (list as Record<string, unknown>[]) : [input];
}

/** What the agent made for the person, and where to find it. The same kind shares one card. */
export function ResultCard({ parts }: { parts: readonly ToolPart[] }) {
  const format = useDateTime();
  const seen = new Set<string>();
  const rows = parts.flatMap((part) =>
    itemsOf(part).flatMap((input, index) => {
      const name = toolName(part);
      const title = String(input.title ?? input.name ?? input.subject ?? t(`tool.${name}` as Parameters<typeof t>[0]));
      if (seen.has(title)) return [];
      seen.add(title);
      return [{ key: `${part.toolCallId}-${index}`, part, name, title, when: typeof input.when === "string" ? format(input.when) : typeof input.due === "string" ? input.due : null }];
    }),
  );
  const shown = RESULT[toolName(parts[0] as ToolPart)];
  const everyDone = parts.every(isFinished);
  return (
    <Shell testid="result-card">
      {rows.map(({ key, part, name, title, when }) => {
        const refused = part.state === "output-denied" || (typeof part.output === "string" && part.output.startsWith("Not allowed"));
        return (
          <div key={key} className="flex items-center gap-3">
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-surface-sunken text-ink-secondary">
              <Icon name={RESULT[name]?.icon ?? "check"} />
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-md font-medium text-ink-primary">{title}</p>
              <p className="text-sm tabular-nums text-ink-muted">{refused ? t("chat.result.notDone") : !isFinished(part) ? t("chat.result.working") : name.startsWith("propose_") ? t("chat.result.proposed") : when ?? t("chat.result.done")}</p>
            </div>
          </div>
        );
      })}
      {shown && everyDone ? (
        <Link href={shown.href} className="focus-ring self-start rounded-sm text-sm text-ink-secondary underline underline-offset-2 transition-colors duration-fast hover:text-ink-primary">
          {t(shown.open)}
        </Link>
      ) : null}
    </Shell>
  );
}

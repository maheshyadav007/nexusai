"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Job } from "@/ui/client/contracts.generated";
import { usePausePst, useResumePst, useStopFindPst, useStopPst } from "@/ui/client/documents";
import { useTimeOnly } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { useApprovals, useStopSession, useUnreadAnswers } from "@/ui/client/sessions";
import { useSettings } from "@/ui/client/settings";
import { useCancelTask, useCockpit, usePauseTask, useResumeTask, useUsage } from "@/ui/client/work";
import { Icon, type IconName } from "@/ui/icons";
import { IconButton } from "@/ui/primitives/IconButton";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { Swap } from "@/ui/primitives/Motion";
import { Progress } from "@/ui/primitives/Progress";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { TextLink } from "@/ui/primitives/TextLink";
import { useToast } from "@/ui/primitives/Toast";
import { ApiRequestError } from "@/ui/client/api";
import { t, type StringKey } from "@/ui/strings";
import { useTypedWord } from "./typedWords";

const ICONS: Readonly<Record<Job["kind"], IconName>> = { sync: "allMail", pst: "file", "pst-search": "search", "pst-upload": "uploaded", triage: "chat", session: "chat", schedule: "schedules", trigger: "chat", model: "background", index: "search", reading: "documents", export: "archive", task: "agent" };
const SESSION = "/agent/sessions/";
// The words the backend uses for a job's state, said the person's way; anything else shows as is.
const STATUS: Readonly<Record<string, StringKey>> = { running: "job.status.running", queued: "job.status.queued", paused: "job.status.paused", waiting: "job.status.waiting", syncing: "job.status.syncing", backfilling: "job.status.backfilling", downloading: "job.status.downloading", "waiting for the model": "job.status.noModel", working: "job.status.working", blocked: "job.status.blocked", input_required: "job.status.inputRequired", reported: "job.status.reported", waiting_budget: "job.status.waitingBudget", waiting_event: "job.status.waitingEvent" };
// A long task's states, for its Pause and Resume.
const TASK_PAUSES = new Set(["queued", "working", "waiting_event", "blocked", "input_required"]);
const TASK_RESUMES = new Set(["paused", "waiting_budget"]);

const status = (job: Job) => (STATUS[job.status] ? t(STATUS[job.status] as StringKey) : job.status);
const counted = (job: Job) => (job.total ? (job.progress != null ? t("job.count", { done: job.progress.toLocaleString(), total: job.total.toLocaleString() }) : t("job.left", { count: job.total.toLocaleString() })) : null);
const share = (job: Job) => (job.total && job.progress != null ? Math.min(100, Math.round((job.progress / job.total) * 100)) : null);

/** Pause and Stop, only where they mean something: an import pauses and stops, a chat or a search
 *  stops, a waiting chat too. Everything here can be stopped, so nothing sits in the island for ever. */
function Controls({ job }: { job: Job }) {
  const toast = useToast();
  // When the app says no (a task still over its budget), say why rather than seem to do nothing.
  const said = { onError: (error: unknown) => toast({ title: error instanceof ApiRequestError ? error.detail.message : t("job.failed") }) };
  const pause = usePausePst();
  const resume = useResumePst();
  const stopFind = useStopFindPst();
  const stopPst = useStopPst();
  const stop = useStopSession();
  const pauseTask = usePauseTask();
  const resumeTask = useResumeTask();
  const stopTask = useCancelTask();
  const task = job.kind === "task" ? Number(job.id.slice("task-".length)) : null;
  const pst = job.kind === "pst" ? Number(job.id.slice("pst-".length)) : null;
  const session = job.link?.startsWith(SESSION) && (job.kind === "session" || job.kind === "schedule") ? job.link.slice(SESSION.length) : null;
  return (
    <span className="flex shrink-0 items-center gap-1">
      {pst !== null && job.status !== "paused" ? <IconButton icon="pause" label={t("job.pause", { title: job.title })} disabled={pause.isPending} onClick={() => pause.mutate(pst)} /> : null}
      {pst !== null && job.status === "paused" ? <IconButton icon="retry" label={t("job.resume", { title: job.title })} disabled={resume.isPending} onClick={() => resume.mutate(pst)} /> : null}
      {pst !== null ? <IconButton icon="stop" label={t("job.stop", { title: job.title })} disabled={stopPst.isPending} onClick={() => stopPst.mutate(pst)} /> : null}
      {job.kind === "pst-search" ? <IconButton icon="stop" label={t("job.stop", { title: job.title })} disabled={stopFind.isPending} onClick={() => stopFind.mutate()} /> : null}
      {session ? <IconButton icon="stop" label={t("job.stop", { title: job.title })} disabled={stop.isPending} onClick={() => stop.mutate(session)} /> : null}
      {task !== null && TASK_PAUSES.has(job.status) ? <IconButton icon="pause" label={t("job.pause", { title: job.title })} disabled={pauseTask.isPending} onClick={() => pauseTask.mutate({ id: task }, said)} /> : null}
      {task !== null && TASK_RESUMES.has(job.status) ? <IconButton icon="retry" label={t("job.resume", { title: job.title })} disabled={resumeTask.isPending} onClick={() => resumeTask.mutate({ id: task }, said)} /> : null}
      {task !== null ? <IconButton icon="stop" label={t("job.stop", { title: job.title })} disabled={stopTask.isPending} onClick={() => stopTask.mutate({ id: task }, said)} /> : null}
    </span>
  );
}

function JobRow({ job }: { job: Job }) {
  const percent = share(job);
  const line = [status(job), counted(job)].filter(Boolean).join(" · ");
  return (
    <li data-testid="activity-job" className="flex items-start gap-3 py-2">
      <Icon name={ICONS[job.kind]} className="mt-1 h-4 w-4 shrink-0 text-ink-secondary" />
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        {job.link ? <Link href={job.link} className="focus-ring truncate rounded-sm text-md text-ink-primary hover:underline">{job.title}</Link> : <span className="truncate text-md text-ink-primary">{job.title}</span>}
        <span className="truncate text-sm tabular-nums text-ink-secondary">{line}</span>
        {job.total ? (
          <span className="flex items-center gap-3">
            <span className="min-w-0 flex-1"><Progress label={job.title} {...(job.progress != null ? { value: job.progress, max: job.total } : {})} /></span>
            {percent !== null ? <span className="w-6 shrink-0 text-right text-sm tabular-nums text-ink-muted">{t("job.percent", { percent })}</span> : null}
          </span>
        ) : null}
      </div>
      <Controls job={job} />
    </li>
  );
}

/** One quiet line on today's model use, under the title, with Details on the right (2026-12-06).
 *  Before any use today it says nothing is running instead. */
function UsageLine({ quiet }: { quiet: boolean }) {
  const usage = useUsage().data;
  if (!usage?.total_today) return quiet ? <p className="py-2 text-md text-ink-secondary">{t("activity.quiet")}</p> : null;
  return (
    <p data-testid="island-usage" className="flex items-center justify-between gap-3 py-1 text-sm tabular-nums text-ink-secondary">
      {t("activity.usage", { tokens: usage.total_today.toLocaleString(), calls: (usage.calls ?? 0).toLocaleString() })}
      <TextLink href="/backoffice?section=usage">{t("activity.usage.open")}</TextLink>
    </p>
  );
}

/** What finished while the person was away: answers not yet read, until they're opened. */
function DoneRecently() {
  const time = useTimeOnly();
  const items = useUnreadAnswers().data?.items ?? [];
  if (!items.length) return null;
  return (
    <section aria-label={t("activity.done")} className="flex flex-col">
      <h3 className="pt-3 text-sm font-medium text-ink-muted">{t("activity.done")}</h3>
      <ul className="flex flex-col">
        {items.map((item) => (
          <li key={item.session} className="flex items-start gap-3 py-2">
            <Icon name={item.routine != null ? "schedules" : "chat"} className="mt-1 h-4 w-4 shrink-0 text-ink-secondary" />
            <span className="flex min-w-0 flex-1 flex-col gap-1">
              <span className="truncate text-md text-ink-primary">{item.title}</span>
              <span className="truncate text-sm tabular-nums text-ink-secondary">{t("activity.newAnswer", { time: time(item.at) })}</span>
            </span>
            <TextLink href={`${SESSION}${item.session}`}>{t("activity.openAnswer")}</TextLink>
          </li>
        ))}
      </ul>
    </section>
  );
}

// How long "just finished" holds the island, and how long each of several jobs shows in turn.
const MOMENT_MS = 6000;
const TURN_MS = 4000;
const PEEK = 3;
// Black like a phone's island, in every theme (2026-12-01): nx-island gives everything inside it the
// island's colors, and the edge only shows where black meets a dark desk.
const PILL = "nx-island focus-ring flex h-island min-w-0 max-w-full items-center gap-2 w-island-width rounded-full border border-line-subtle bg-surface-raised px-4 text-md text-ink-secondary shadow-raised transition-colors duration-fast hover:text-ink-primary";

interface Moment {
  key: string;
  tone: "failed" | "waiting" | "done";
  text: string;
  detail?: string;
  action: string;
  href: string;
}

/** An answer that arrives while the app is open: shown for a moment, then left to the panel. */
function useJustFinished(): Moment | null {
  const items = useUnreadAnswers().data?.items;
  const seen = useRef<Set<string> | null>(null);
  const [moment, setMoment] = useState<Moment | null>(null);
  useEffect(() => {
    if (!items) return;
    // What was already unread when the app opened isn't news; only what arrives after.
    if (seen.current === null) {
      seen.current = new Set(items.map((item) => item.session));
      return;
    }
    const fresh = items.find((item) => !seen.current?.has(item.session));
    items.forEach((item) => seen.current?.add(item.session));
    if (!fresh) return;
    setMoment({ key: `done-${fresh.session}`, tone: "done", text: t("island.ready", { title: fresh.title }), detail: t("island.newAnswer"), action: t("island.open"), href: `${SESSION}${fresh.session}` });
    const timer = setTimeout(() => setMoment(null), MOMENT_MS);
    return () => clearTimeout(timer);
  }, [items]);
  return moment;
}

/** What the island says before any running work: something broke, then something needs the
 *  person, then an answer that just arrived. One line, never two. */
function useMoment(): Moment | null {
  const broken = (useCockpit().data?.health ?? []).find((item) => item.state === "problem");
  const asking = (useApprovals().data?.approvals ?? []).find((item) => item.status === "pending");
  const finished = useJustFinished();
  if (broken) return { key: `broken-${broken.id}`, tone: "failed", text: `${broken.label}: ${broken.detail}`, action: t("island.fix"), href: broken.link ?? "/backoffice?section=overview" };
  if (asking) return { key: `asking-${asking.id}`, tone: "waiting", text: asking.summary, action: t("island.review"), href: `${SESSION}${asking.session}` };
  return finished;
}

/** Several jobs take turns at the front, a few seconds each. */
function useTurn(count: number): number {
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    if (count < 2) return;
    const timer = setInterval(() => setTurn((value) => value + 1), TURN_MS);
    return () => clearInterval(timer);
  }, [count]);
  return count ? turn % count : 0;
}

const ACTION_TONE = { failed: "text-status-danger", waiting: "text-agent-waiting", done: "text-accent-default" } as const;

/** Hovering a busy island shows the top few with their bars, before the full panel. */
function Peek({ jobs }: { jobs: readonly Job[] }) {
  return (
    <div aria-hidden className="nx-island pointer-events-none absolute left-1/2 top-full z-float mt-2 flex w-popover -translate-x-1/2 flex-col gap-2 rounded-lg border border-line-subtle bg-surface-raised p-3 text-ink-primary shadow-overlay">
      {jobs.slice(0, PEEK).map((job) => {
        const percent = share(job);
        return (
          <div key={job.id} className="flex flex-col gap-1">
            <span className="flex justify-between gap-3 text-sm"><span className="truncate text-ink-primary">{job.title}</span><span className="shrink-0 tabular-nums text-ink-muted">{percent !== null ? t("job.percent", { percent }) : counted(job) ?? status(job)}</span></span>
            {job.total ? <Progress label={job.title} {...(job.progress != null ? { value: job.progress, max: job.total } : {})} /> : null}
          </div>
        );
      })}
      <span className="text-sm text-ink-muted">{t("island.peek")}</span>
    </div>
  );
}

const WORDS = t("island.words").split(", ");

/** Nothing running: Posty off duty. A stamp, not a dot, and soft italic words typed one letter at a
 *  time, so it never looks like work is going on (2026-12-01). Off in Appearance: "All quiet". */
function Chilling() {
  const lead = useLeadName();
  // The lead's own name, as the person may have renamed it; until it's known, plainly quiet.
  const words = (useSettings().data?.island_words ?? true) && Boolean(lead);
  const typed = useTypedWord(WORDS, words);
  return (
    <>
      <Icon name="chilling" className="h-4 w-4 shrink-0 text-ink-muted" />
      <span data-testid="island-chilling" className="min-w-0 flex-1 truncate text-left text-ink-muted">
        {words ? t("island.chill", { name: lead, word: typed.text }) : t("island.quiet")}
        {words && typed.typing ? <span aria-hidden className="ml-px inline-block h-4 w-px translate-y-1 bg-ink-muted" /> : null}
      </span>
      <span className="sr-only">{t("activity.idle")}</span>
    </>
  );
}

/** The island in the middle of the top bar: it grows when there's something to say and settles
 *  back when there isn't. A moment (broken, needs you, just finished) is a link to it; otherwise
 *  a click opens everything the app is doing. */
export function ActivityIsland({ jobs = [] }: { jobs?: readonly Job[] }) {
  const moment = useMoment();
  const turn = useTurn(jobs.length);
  const [open, setOpen] = useState(false);
  const [hover, setHover] = useState(false);
  const first = jobs[turn];
  const fresh = useUnreadAnswers().data?.items.length ?? 0;
  const percent = first ? share(first) : null;
  let body: ReactNode;
  // Something that needs the person is said first, but a click still opens the island: what it
  // says is its first row there, with everything else that's running below (2026-12-06).
  if (moment) {
    body = (
      <Swap value={moment.key} className="flex min-w-0 max-w-full items-center gap-2">
        {moment.tone === "done" ? <Icon name="check" className="h-3 w-3 shrink-0 text-status-success" /> : <StatusDot tone={moment.tone} />}
        <span className="min-w-0 truncate text-ink-primary">{moment.text}</span>
        {moment.detail ? <span className="shrink-0 text-sm text-ink-muted">{moment.detail}</span> : null}
        {jobs.length ? <span className="shrink-0 rounded-full border border-line-strong/40 px-2 text-sm tabular-nums text-ink-secondary">{t("activity.more", { count: jobs.length })}</span> : null}
      </Swap>
    );
  } else if (first) {
    body = (
      <>
        <StatusDot tone="running" />
        <Swap value={first.id} className="min-w-0 truncate"><span className="truncate">{first.title}</span></Swap>
        {jobs.length === 1 && counted(first) ? <span className="shrink-0 text-sm tabular-nums text-ink-muted">{counted(first)}</span> : null}
        {percent !== null ? <span className="w-7 shrink-0"><Progress label={first.title} value={percent} /></span> : null}
        {jobs.length > 1 ? <span className="shrink-0 rounded-full border border-line-strong/40 px-2 text-sm tabular-nums text-ink-secondary">{t("activity.more", { count: jobs.length - 1 })}</span> : null}
      </>
    );
  } else {
    body = (
      <>
        <Chilling />
        {fresh ? <span className="sr-only">{t("chat.newCount", { count: fresh })}</span> : null}
      </>
    );
  }
  const trigger = <Pressable data-testid={moment ? `island-${moment.tone}` : first ? "activity-running" : "activity-idle"} className={PILL}>{body}</Pressable>;
  return (
    <div className="relative flex min-w-0 max-w-full justify-center" onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}>
      <Popover label={t("activity.title")} trigger={trigger} align="center" size="panel" tone="island" open={open} onOpenChange={(next) => { setOpen(next); setHover(false); }}>
        <div className="flex flex-col px-2">
          <div className="flex items-baseline justify-between gap-3 pb-1">
            <h2 className="text-lg font-medium text-ink-primary">{t("activity.title")}</h2>
            {jobs.length ? <span className="text-sm tabular-nums text-ink-muted">{t("activity.now", { count: jobs.length })}</span> : null}
          </div>
          {moment ? (
            <Link href={moment.href} data-testid="island-moment" onClick={() => setOpen(false)} className="focus-ring mt-2 flex items-center gap-2 rounded-md px-2 py-2 transition-colors duration-fast hover:bg-hover">
              {moment.tone === "done" ? <Icon name="check" className="h-3 w-3 shrink-0 text-status-success" /> : <StatusDot tone={moment.tone} />}
              <span className="min-w-0 flex-1 truncate text-md text-ink-primary">{moment.text}</span>
              <span className={`shrink-0 text-sm font-medium ${ACTION_TONE[moment.tone]}`}>{moment.action}</span>
            </Link>
          ) : null}
          <UsageLine quiet={!jobs.length && !moment} />
          {jobs.length ? (
            <section aria-label={t("activity.nowTitle")} className="flex flex-col">
              <h3 className="pt-2 text-sm font-medium text-ink-muted">{t("activity.nowTitle")}</h3>
              <ul className="flex flex-col">{jobs.map((job) => <JobRow key={job.id} job={job} />)}</ul>
            </section>
          ) : null}
          <DoneRecently />
          <p className="flex justify-end pt-3 text-sm"><TextLink href="/backoffice?section=overview">{t("activity.open")}</TextLink></p>
        </div>
      </Popover>
      {hover && !open && jobs.length > 1 ? <Peek jobs={jobs} /> : null}
    </div>
  );
}

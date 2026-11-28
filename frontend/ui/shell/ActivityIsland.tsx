"use client";

import Link from "next/link";
import type { Job } from "@/ui/client/contracts.generated";
import { usePausePst, useResumePst, useStopFindPst } from "@/ui/client/documents";
import { useTimeOnly } from "@/ui/client/format";
import { useStopSession, useUnreadAnswers } from "@/ui/client/sessions";
import { Icon, type IconName } from "@/ui/icons";
import { IconButton } from "@/ui/primitives/IconButton";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { Progress } from "@/ui/primitives/Progress";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { TextLink } from "@/ui/primitives/TextLink";
import { t, type StringKey } from "@/ui/strings";

const ICONS: Readonly<Record<Job["kind"], IconName>> = { sync: "allMail", pst: "file", "pst-search": "search", "pst-upload": "uploaded", triage: "chat", session: "chat", schedule: "schedules", trigger: "chat", model: "background", index: "search", reading: "documents" };
const SESSION = "/agent/sessions/";
// The words the backend uses for a job's state, said the person's way; anything else shows as is.
const STATUS: Readonly<Record<string, StringKey>> = { running: "job.status.running", queued: "job.status.queued", paused: "job.status.paused", waiting: "job.status.waiting", syncing: "job.status.syncing", backfilling: "job.status.backfilling", downloading: "job.status.downloading", "waiting for the model": "job.status.noModel" };

const status = (job: Job) => (STATUS[job.status] ? t(STATUS[job.status] as StringKey) : job.status);
const counted = (job: Job) => (job.total ? (job.progress != null ? t("job.count", { done: job.progress.toLocaleString(), total: job.total.toLocaleString() }) : t("job.left", { count: job.total.toLocaleString() })) : null);
const share = (job: Job) => (job.total && job.progress != null ? Math.min(100, Math.round((job.progress / job.total) * 100)) : null);

/** Pause and Stop, only where they mean something: an import pauses, a chat or a search stops. */
function Controls({ job }: { job: Job }) {
  const pause = usePausePst();
  const resume = useResumePst();
  const stopFind = useStopFindPst();
  const stop = useStopSession();
  const pst = job.kind === "pst" ? Number(job.id.slice("pst-".length)) : null;
  const session = job.link?.startsWith(SESSION) && (job.kind === "session" || job.kind === "schedule") ? job.link.slice(SESSION.length) : null;
  return (
    <span className="flex shrink-0 items-center gap-1">
      {pst !== null && job.status !== "paused" ? <IconButton icon="pause" label={t("job.pause", { title: job.title })} disabled={pause.isPending} onClick={() => pause.mutate(pst)} /> : null}
      {pst !== null && job.status === "paused" ? <IconButton icon="retry" label={t("job.resume", { title: job.title })} disabled={resume.isPending} onClick={() => resume.mutate(pst)} /> : null}
      {job.kind === "pst-search" ? <IconButton icon="stop" label={t("job.stop", { title: job.title })} disabled={stopFind.isPending} onClick={() => stopFind.mutate()} /> : null}
      {session && job.status !== "waiting" ? <IconButton icon="stop" label={t("job.stop", { title: job.title })} disabled={stop.isPending} onClick={() => stop.mutate(session)} /> : null}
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

/** The island in the middle of the top bar: quiet when nothing runs, the one thing that matters
 *  most while something does, and a click opens everything the app is doing. */
export function ActivityIsland({ jobs = [] }: { jobs?: readonly Job[] }) {
  const [first] = jobs;
  const fresh = useUnreadAnswers().data?.items.length ?? 0;
  const percent = first ? share(first) : null;
  const trigger = (
    <Pressable data-testid={first ? "activity-running" : "activity-idle"} className="focus-ring flex min-w-0 max-w-full items-center gap-2 rounded-full bg-surface-raised px-3 py-1 text-md text-ink-secondary shadow-raised transition-colors duration-fast hover:text-ink-primary">
      <StatusDot tone={first ? "running" : "done"} />
      <span className="min-w-0 truncate">{first ? first.title : t("activity.idle")}</span>
      {first && jobs.length === 1 && counted(first) ? <span className="shrink-0 text-sm tabular-nums text-ink-muted">{counted(first)}</span> : null}
      {first && percent !== null ? <span className="w-7 shrink-0"><Progress label={first.title} value={percent} /></span> : null}
      {jobs.length > 1 ? <span className="shrink-0 rounded-full bg-surface-sunken px-2 text-sm tabular-nums text-ink-secondary">{t("activity.more", { count: jobs.length - 1 })}</span> : null}
      {!first && fresh ? <span className="sr-only">{t("chat.newCount", { count: fresh })}</span> : null}
    </Pressable>
  );
  return (
    <Popover label={t("activity.title")} trigger={trigger} align="center" size="panel">
      <div className="flex flex-col px-2">
        <div className="flex items-baseline justify-between gap-3 pb-1">
          <h2 className="font-serif text-lg text-ink-primary">{t("activity.title")}</h2>
          {jobs.length ? <span className="text-sm tabular-nums text-ink-muted">{t("activity.now", { count: jobs.length })}</span> : null}
        </div>
        {jobs.length ? (
          <section aria-label={t("activity.nowTitle")} className="flex flex-col">
            <h3 className="pt-2 text-sm font-medium text-ink-muted">{t("activity.nowTitle")}</h3>
            <ul className="flex flex-col">{jobs.map((job) => <JobRow key={job.id} job={job} />)}</ul>
          </section>
        ) : <p className="py-2 text-md text-ink-secondary">{t("activity.quiet")}</p>}
        <DoneRecently />
        <p className="pt-3 text-sm"><TextLink href="/cockpit">{t("activity.open")}</TextLink></p>
      </div>
    </Popover>
  );
}

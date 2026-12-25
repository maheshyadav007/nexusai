"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { command, query } from "@/ui/client/api";
import { useHomeReady, useLeadName } from "@/ui/client/home";
import { useMailStatus } from "@/ui/client/mail";
import { useModelStatus } from "@/ui/client/models";
import { useDismissChecklist, useOnboarding } from "@/ui/client/onboarding";
import { useSessions } from "@/ui/client/sessions";
import { useAgentName, useToday } from "@/ui/client/work";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { SearchProgress } from "@/ui/features/settings/LocalModelSettings";
import { Button } from "@/ui/primitives/Button";
import { Pressable } from "@/ui/primitives/Pressable";
import { Tooltip } from "@/ui/primitives/Tooltip";
import { useSidebarCollapsed } from "@/ui/shell/NavSidebar";
import { Dialog } from "@/ui/primitives/Dialog";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { t, type StringKey } from "@/ui/strings";

type Tone = "done" | "running" | "waiting" | "failed" | "idle";

export interface SetupStep {
  id: string;
  title: StringKey;
  detail: string;
  tone: Tone;
  action?: { label: StringKey; href?: string; run?: () => void; loading?: boolean };
  extra?: React.ReactNode;
}

/** Setup hands over to Today with this, so the welcome opens once, right after setup, and never
 * again on a reload, another window or another browser. */
export const WELCOME_PARAM = "welcome";

/** Everything that happens after setup, in one place and in the lead's voice: what it's doing,
 * the one thing it needs from the person, and when the first brief comes. Only what's required:
 * optional extras live in Settings. Gone once all of it is done. */
function useSteps(): { steps: SetupStep[]; loaded: boolean; failed: boolean } {
  const ready = useHomeReady();
  const lead = useLeadName();
  const agentName = useAgentName();
  const mail = useMailStatus();
  const model = useModelStatus();
  const sessions = useSessions("");
  const today = useToday();
  const assistant = useAssistant();
  const client = useQueryClient();
  const organization = useQuery({ queryKey: ["mail-organization"], queryFn: () => query("mail.organization", {}), enabled: ready, refetchInterval: 5000 });
  const sorting = useQuery({ queryKey: ["mail-sort"], queryFn: () => query("mail.sort.get", {}), enabled: ready });
  const retry = useMutation({ mutationFn: () => command("mailAgent.retryLearning", {}), onSuccess: () => client.invalidateQueries({ queryKey: ["mail-organization"] }) });
  // Mail that wasn't sorted can leave a few unsure groups. Their guesses are kept in one press.
  const keep = useMutation({ mutationFn: () => command("mail.learning.finish", { importance: {} }), onSuccess: () => Promise.all(["mail-organization", "threads", "today"].map((key) => client.invalidateQueries({ queryKey: [key] }))) });

  const hasMail = Boolean(mail.data?.account);
  const hasModel = Boolean(model.data?.connected);
  const state = organization.data?.state ?? "idle";
  const learned = hasMail && (state === "done" || state === "asking");
  const meetings = (sessions.data?.sessions ?? []).filter((row) => row.agent === "interview");
  const met = meetings.some((row) => row.status === "done");
  const meeting = meetings.find((row) => row.status !== "done");
  const briefed = Boolean(today.data?.prep_at);
  const downloading = (mail.data?.total ?? 0) > (mail.data?.done ?? 0);

  const steps: SetupStep[] = [];
  if (!hasMail) steps.push({ id: "mail", title: "start.mail.title", detail: t("start.mail.detail", { name: lead }), tone: "waiting", action: { label: "start.connect", href: "/connectors?connector=email" } });
  if (!hasModel) steps.push({ id: "model", title: "start.model.title", detail: t("start.model.detail", { name: lead }), tone: "waiting", action: { label: "start.connect", href: "/settings?section=models" } });

  const reading: SetupStep = { id: "reading", title: "start.reading.title", detail: t("start.reading.waiting"), tone: "idle", extra: <SearchProgress /> };
  if (!hasMail) reading.detail = t("start.reading.needsMail");
  else if (state === "failed") Object.assign(reading, { detail: t("start.reading.failed"), tone: "failed", action: { label: "start.retry", run: () => retry.mutate(), loading: retry.isPending }, extra: retry.error ? <p role="alert" className="text-sm text-status-danger">{retry.error.message}</p> : null });
  else if (state === "asking") Object.assign(reading, { detail: t("start.reading.asking", { name: lead }), tone: "waiting", action: { label: "start.reading.keep", run: () => keep.mutate(), loading: keep.isPending } });
  else if (learned) Object.assign(reading, { detail: t("start.reading.done"), tone: "done" });
  else if (downloading) Object.assign(reading, { detail: t("start.reading.downloading", { done: (mail.data?.done ?? 0).toLocaleString(), total: (mail.data?.total ?? 0).toLocaleString() }), tone: "running" });
  // Reading waits until the person has sorted, so the AI never reads what they keep from it.
  else if (sorting.data?.state === "ready" || sorting.data?.state === "preparing") Object.assign(reading, { detail: t("start.reading.sorting", { name: lead }), tone: "waiting", action: { label: "mail.sort.card.open", href: SORT } });
  else if (state === "learning") Object.assign(reading, { detail: t("start.reading.progress", { done: organization.data?.done ?? 0, total: organization.data?.total ?? 0 }), tone: "running" });
  steps.push(reading);

  const questions: SetupStep = { id: "questions", title: "start.questions.title", detail: t("start.questions.later"), tone: "idle" };
  if (met) Object.assign(questions, { detail: t("start.questions.done"), tone: "done" });
  else if (meeting) Object.assign(questions, { detail: t("start.questions.open", { name: lead }), tone: "waiting", action: { label: "start.open", href: `/agent/sessions/${meeting.id}` } });
  // Once the mail is read it starts by itself, with questions about that mail. A button before
  // then started a second meeting on top of the one that followed.
  else if (hasModel && hasMail && !learned && state !== "failed") Object.assign(questions, { detail: t("start.questions.after", { name: lead }), tone: "idle" });
  else if (hasModel) Object.assign(questions, { detail: t("start.questions.ready"), tone: "waiting", action: { label: "start.begin", run: () => assistant.start({ title: t("setup.interview.label", { agent: agentName("interview") }), agent: "interview" }) } });
  steps.push(questions);

  steps.push(briefed ? { id: "brief", title: "start.brief.title", detail: t("start.brief.done"), tone: "done" } : { id: "brief", title: "start.brief.title", detail: t("start.brief.waiting"), tone: "idle" });
  return { steps, loaded: Boolean(mail.data && model.data && organization.data && sessions.data && today.data), failed: hasMail && state === "failed" };
}

function StepList({ steps }: { steps: SetupStep[] }) {
  return (
    <ol className="flex flex-col">
      {steps.map((step) => (
        <li key={step.id} data-testid="start-step" className="flex items-start gap-3 border-b border-line-subtle py-3 last:border-b-0">
          <span className="pt-2">
            <StatusDot tone={step.tone} />
          </span>
          <span className="flex min-w-0 flex-1 flex-col gap-1">
            <span className="text-md text-ink-primary">{t(step.title)}</span>
            <span role={step.tone === "failed" ? "alert" : undefined} className="text-sm text-ink-muted">{step.detail}</span>
            {step.tone === "running" || step.id === "reading" ? step.extra : null}
          </span>
          {step.action ? (
            step.action.href ? (
              <Link href={step.action.href} className="focus-ring shrink-0 rounded-md px-2 py-1 text-md text-accent-primary hover:bg-hover">
                {t(step.action.label)}
              </Link>
            ) : (
              <Button className="shrink-0" loading={step.action.loading ?? false} onClick={step.action.run}>
                {t(step.action.label)}
              </Button>
            )
          ) : null}
        </li>
      ))}
    </ol>
  );
}

// Without these nothing else can happen, so they keep setup on Today: no Later.
const NEEDED = new Set(["mail", "model"]);
const SORT = "/mail/sort";
export const SORTING = "sorting";

/** Shown while a new mailbox waits to be sorted, since the AI reads nothing until it is. It stays
 *  whatever setup's Later says. */
function useSortStep(): SetupStep | null {
  const ready = useHomeReady();
  // Kept current by events (mail.sortChanged), so nothing here asks again on a timer.
  const data = useQuery({ queryKey: ["mail-sort"], queryFn: () => query("mail.sort.get", {}), enabled: ready }).data;
  if (data?.state !== "ready" && data?.state !== "preparing") return null;
  // The same figure the sorting page starts with: what it would keep from the AI.
  const automated = (data.senders ?? []).filter((sender) => sender.side === "ignores").reduce((n, sender) => n + sender.count, 0) + (data.calendar ?? 0);
  const detail = data.state === "preparing" ? t("mail.sort.card.preparing") : automated ? t("mail.sort.card.ready", { count: automated.toLocaleString() }) : t("mail.sort.card.none");
  return { id: SORTING, title: "mail.sort.card.title", detail, tone: "waiting", action: { label: "mail.sort.card.open", href: SORT } };
}

/** Where setup stands, for Today's letter and the sidebar's row: how far along, the lines the letter
 *  shows, and whether it's on Today or waiting in the sidebar after Later. */
export function useSetup() {
  const onboarding = useOnboarding();
  const { steps, loaded, failed } = useSteps();
  const sort = useSortStep();
  const left = steps.filter((step) => step.tone !== "done");
  const needed = left.some((step) => NEEDED.has(step.id));
  const unfinished = Boolean(loaded && onboarding.data?.completed && left.length);
  // Later moves it to the sidebar, except when reading failed or something needed is missing.
  const onToday = unfinished && (failed || needed || !onboarding.data?.checklist_dismissed);
  // Until it's sorted the AI reads nothing, so that line is first, and reading's own step isn't said too.
  const now = left.filter((step) => (needed ? NEEDED.has(step.id) || step.tone === "failed" : step.action || step.tone === "running") && step.action?.href !== SORT);
  const going = !onToday ? [] : now.length || sort ? now : left.slice(0, 1);
  const lines = sort ? [sort, ...going] : going;
  return { steps, lines, done: steps.length - left.length, total: steps.length, canWait: !failed && !needed, inSidebar: unfinished && !onToday };
}

/** Posty's hello, once, right after setup: what happens next. The letter then carries what's left. */
export function SetupWelcome() {
  const lead = useLeadName();
  const { steps, lines } = useSetup();
  const showing = lines.length > 0;
  const [open, setOpen] = useState(false);
  const [welcome, setWelcome] = useState(false);
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (!params.has(WELCOME_PARAM)) return;
    setWelcome(true);
    params.delete(WELCOME_PARAM);
    window.history.replaceState(null, "", `${window.location.pathname}${params.size ? `?${params}` : ""}`);
  }, []);
  useEffect(() => {
    if (welcome && showing) {
      setOpen(true);
      setWelcome(false);
    }
  }, [welcome, showing]);
  return (
    <Dialog title={t("start.welcome.title", { name: lead })} description={t("start.welcome.description")} open={open} onOpenChange={setOpen}>
      <StepList steps={steps} />
      <footer className="mt-4 flex justify-end">
        <Button variant="primary" onClick={() => setOpen(false)}>{t("start.welcome.close")}</Button>
      </footer>
    </Dialog>
  );
}

/** How far setup is, as a ring that fills. */
export function SetupRing({ done, total }: { done: number; total: number }) {
  return (
    <svg aria-hidden viewBox="0 0 36 36" className="h-4 w-4 shrink-0 -rotate-90">
      <circle cx="18" cy="18" r="14" fill="none" strokeWidth="5" className="stroke-line-strong" />
      <circle cx="18" cy="18" r="14" fill="none" strokeWidth="5" className="stroke-status-success" strokeDasharray={`${(88 * done) / Math.max(1, total)} 88`} />
    </svg>
  );
}

/** Setup waiting after Later: how far along, and a press brings it back to Today. */
export function SetupRow() {
  const collapsed = useSidebarCollapsed();
  const setup = useSetup();
  const back = useDismissChecklist();
  const router = useRouter();
  if (!setup.inSidebar) return null;
  const count = t("nav.setup.count", { done: setup.done, total: setup.total });
  const open = () => back.mutate(true, { onSuccess: () => router.push("/today") });
  return (
    <li data-testid="nav-setup" className="mt-1">
      <Tooltip content={t("nav.setup.about")} side="right">
        <Pressable onClick={open} aria-label={`${t("nav.setup")} ${count}`} className={`focus-ring press flex w-full items-center gap-2 rounded-md px-2 py-1 text-md text-ink-secondary hover:bg-hover hover:text-ink-primary ${collapsed ? "justify-center" : ""}`}>
          <SetupRing done={setup.done} total={setup.total} />
          {collapsed ? null : <><span className="flex-1 text-left">{t("nav.setup")}</span><span className="text-sm tabular-nums text-ink-muted">{count}</span></>}
        </Pressable>
      </Tooltip>
    </li>
  );
}

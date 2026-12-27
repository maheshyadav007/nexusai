"use client";

import type { ReactNode } from "react";
import type { RoutineRunRow } from "@/ui/client/contracts.generated";
import { useRunTime } from "@/ui/client/format";
import { useUnreadAnswers } from "@/ui/client/sessions";
import { useRunAgain } from "@/ui/client/work";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { ListRow } from "@/ui/primitives/List";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { NewMark } from "@/ui/primitives/NewMark";
import { StateMark } from "@/ui/primitives/StateMark";
import { Folded, Section } from "@/ui/primitives/Section";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import { runMark, runWord } from "../RoutineParts";

const FIRST = 8;

/** When a run was, in the column every run's time is in. */
export function RunTime({ time }: { time: string }) {
  const said = useRunTime();
  return <span className="w-full text-left text-md tabular-nums text-ink-muted">{said(time, t("routines.section.today"))}</span>;
}

function RunRow({ run, fresh, again: retry }: { run: RoutineRunRow; fresh: boolean; again: boolean }) {
  const again = useRunAgain();
  const toast = useToast();
  const assistant = useAssistant();
  const { session, result } = run;
  const bad = result === "failed" || result === "needs_you" || run.status === "failed";
  const items: MenuItem[] = retry && bad && !run.trial ? [{ id: "again", label: t("routine.run.again"), icon: "play", onSelect: () => again.mutate(run.id, { onError: (error) => toast({ title: error.message, tone: "danger" }) }) }] : [];
  const word = run.trial ? t("routine.run.try") : bad || !result ? runWord(run) : "";
  return (
    <ContextMenu items={items}>
      <ListRow
        plain
        testid="routine-run"
        leadWidth="day"
        lead={<RunTime time={run.time} />}
        title={<span title={run.summary ?? undefined} className="flex min-w-0 items-center gap-3"><StateMark state={runMark(run)} /><span className="truncate">{run.summary || runWord(run)}</span></span>}
        trailing={
          <span className="flex items-center gap-3 text-md">
            {/* A run with nothing to say shows its word in its place already. */}
            {word && run.summary ? <span className={bad ? "font-medium text-status-warning" : "text-ink-muted"}>{word}</span> : null}
            {fresh ? <NewMark /> : null}
          </span>
        }
        {...(session ? { onOpen: () => assistant.openSession(session) } : {})}
      />
    </ContextMenu>
  );
}

/** What stands under every routine's facts, whatever kind it is. */
export function Recent({ end, children }: { end?: ReactNode; children: ReactNode }) {
  return <div className="-mx-3"><Section title={t("routines.recent")} end={end}>{children}</Section></div>;
}

export function NoRuns() {
  return <p className="px-3 text-md text-ink-muted">{t("routine.runs.none")}</p>;
}

/** Its runs, newest first; a click opens the chat a run was in. `again` offers Run again on one
 *  that failed. */
export function RunList({ runs, again = true }: { runs: readonly RoutineRunRow[]; again?: boolean }) {
  const unread = useUnreadAnswers().data?.items ?? [];
  if (!runs.length) return <NoRuns />;
  // Runs that share a chat are news once, on the latest.
  const fresh = (run: RoutineRunRow) => unread.some((item) => item.session === run.session) && runs.find((one) => one.session === run.session) === run;
  return <Folded rows={runs} first={FIRST}>{(run) => <RunRow key={run.id} run={run} fresh={fresh(run)} again={again} />}</Folded>;
}

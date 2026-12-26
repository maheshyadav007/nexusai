"use client";

import type { ReactNode } from "react";
import type { RoutineRow, RoutineRunRow } from "@/ui/client/contracts.generated";
import { useRelativeTime } from "@/ui/client/format";
import { StatusDot } from "@/ui/primitives/StatusDot";
import type { MarkState } from "@/ui/primitives/StateMark";
import { TextLink } from "@/ui/primitives/TextLink";
import { t, type StringKey } from "@/ui/strings";

type Result = NonNullable<RoutineRunRow["result"]>;
type Tone = Parameters<typeof StatusDot>[0]["tone"];

/** Each checked result's dot: done, nothing new (quiet), needs you, failed. */
export const RESULT_TONES: Readonly<Record<Result, Tone>> = { done: "done", nothing_new: "idle", needs_you: "waiting", failed: "failed" };

/** A run's word: its checked result, or how far it got before one. */
export function runWord(run: RoutineRunRow): string {
  if (run.result) return t(`routine.result.${run.result}` as StringKey);
  if (run.status === "waiting") return t("routine.result.waiting");
  return t(run.status === "running" ? "routine.result.running" : "routines.run.pending");
}

export function runTone(run: RoutineRunRow): Tone {
  if (run.result) return RESULT_TONES[run.result];
  return run.status === "running" || run.status === "waiting" ? "running" : "idle";
}

const RUN_MARKS: Readonly<Record<Result, MarkState>> = { done: "done", nothing_new: "done", needs_you: "asks", failed: "stopped" };
/** A run's ring, as any session's. */
export const runMark = (run: RoutineRunRow): MarkState => (run.result ? RUN_MARKS[run.result] : run.status === "failed" ? "stopped" : run.status === "waiting" ? "asks" : run.status === "running" ? "working" : "next");

/** "Done · 2 hours ago" with its dot, for a list row's trailing side. */
export function LastResult({ run }: { run: RoutineRunRow | null | undefined }) {
  const relative = useRelativeTime();
  if (!run) return <span className="whitespace-nowrap text-sm text-ink-muted">{t("routine.never")}</span>;
  return (
    <span data-testid="routine-result" className="flex items-center gap-2 whitespace-nowrap text-sm text-ink-secondary">
      <StatusDot tone={runTone(run)} />
      {t("routine.result.at", { result: runWord(run), when: relative(run.time) })}
    </span>
  );
}

function Fact({ term, children }: { term: StringKey; children: ReactNode }) {
  return (
    <div className="flex gap-5">
      <dt className="w-guide shrink-0 text-md text-ink-muted">{t(term)}</dt>
      <dd className="min-w-0 flex-1 text-md text-ink-primary">{children}</dd>
    </div>
  );
}

/** What a routine does, in sentences: how (its skill and inputs), who helps, where the result
 *  goes, how the app checks it, and what it never does. The card and the page share it. */
export function RoutineFacts({ routine, never = false }: { routine: RoutineRow; never?: boolean }) {
  const values = Object.values(routine.arguments ?? {}).filter(Boolean);
  const skills = routine.skills ?? [];
  return (
    <dl className="flex flex-col gap-2">
      <Fact term="routine.how">
        {skills.length ? (
          <>
            {skills.map((name, index) => (
              <span key={name}>
                {index ? ", " : ""}
                {t("routine.skill", { name: "" })}
                <TextLink href={`/addons/skill/${encodeURIComponent(name)}`}>{name}</TextLink>
              </span>
            ))}
            {values.length ? ` · ${values.join(" · ")}` : ""}
          </>
        ) : (
          routine.outcome
        )}
      </Fact>
      {(routine.helpers ?? []).length ? <Fact term="routine.whoHelps">{(routine.helpers ?? []).join(", ")}</Fact> : null}
      <Fact term="routine.result">{routine.deliver_to === "chat" || !routine.deliver_to ? t("routine.inChat") : routine.deliver_to}</Fact>
      {routine.success_check ? <Fact term="routine.doneWhen">{routine.success_check}</Fact> : null}
      {routine.avoid ? <Fact term="routine.avoid">{routine.avoid}</Fact> : null}
      {never ? <Fact term="routine.never.label">{t("routine.neverDeletes")}</Fact> : null}
    </dl>
  );
}

"use client";

import { useRoutineAttention } from "@/ui/client/work";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";
import { runTone } from "./RoutineParts";

/** Under the brief on Today: each routine whose last run needs the person or failed, until they
 *  open it. Done and Nothing new stay quiet (decided 2026-12-02). */
export function RoutineAttention() {
  const found = useRoutineAttention();
  const rows = found.data?.routines ?? [];
  if (!rows.length) return null;
  return (
    <section aria-label={t("routine.today.title")} data-testid="routine-attention" className="flex flex-col gap-2">
      <h2 className="text-sm font-medium text-ink-muted">{t("routine.today.title")}</h2>
      <ul className="flex flex-col">
        {rows.map((routine) => {
          const run = routine.last_run;
          if (!run) return null;
          return (
            <li key={routine.id} className="flex items-start gap-3 border-b border-line-subtle py-2 last:border-b-0">
              <span className="pt-2"><StatusDot tone={runTone(run)} /></span>
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="text-md text-ink-primary">{t(run.result === "failed" ? "routine.today.failed" : "routine.today.needs", { name: routine.name })}</span>
                {run.summary ? <span className="text-sm text-ink-secondary">{run.summary}</span> : null}
              </span>
              <TextLink href={`/agent/schedules/${routine.id}`} className="text-md">{t("routine.today.open")}</TextLink>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

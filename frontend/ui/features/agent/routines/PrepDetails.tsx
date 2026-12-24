"use client";

import type { ScheduleRow } from "@/ui/client/contracts.generated";
import { useDateTime } from "@/ui/client/format";
import { useRunSchedule } from "@/ui/client/work";
import { SessionGeneration } from "@/ui/features/agent/SessionGeneration";
import { SessionLink } from "@/ui/features/assistant/SessionLink";
import { Button } from "@/ui/primitives/Button";
import { t } from "@/ui/strings";
import { RoutineRuns } from "../RoutineRuns";
import { ScheduleForm } from "../ScheduleForm";
import { useCadence } from "./useCadence";

/** The daily prep: what it is, when it runs next, and what it did last, above the form that changes it. */
export function PrepDetails({ row, onDone }: { row: ScheduleRow; onDone: () => void }) {
  const run = useRunSchedule();
  const cadence = useCadence();
  const format = useDateTime(row.timezone);
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-3">
        <p className="text-md tabular-nums text-ink-secondary">
          {cadence(row)}
          {row.enabled !== false && row.next_run ? ` · ${t("schedules.nextIn", { when: format(row.next_run) })}` : ""}
          {row.enabled === false ? ` · ${t("schedules.paused")}` : ""}
        </p>
        {row.last_run ? <p className="text-sm tabular-nums text-ink-muted">{t("schedules.ranLast", { when: format(row.last_run) })}</p> : null}
        <div className="flex flex-wrap items-center gap-3">
          <Button loading={run.isPending} onClick={() => row.id != null && run.mutate(row.id)}>{t("schedules.runNow")}</Button>
          {row.last_session ? <SessionLink className="text-md" session={row.last_session}>{t("schedules.lastRun")}</SessionLink> : null}
        </div>
        <SessionGeneration session={row.last_session} />
      </div>
      {row.id != null ? <RoutineRuns schedule={row.id} /> : null}
      <ScheduleForm key={row.updated ?? row.id} initial={row} onSaved={onDone} />
    </div>
  );
}


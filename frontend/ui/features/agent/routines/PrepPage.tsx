"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useRelativeTime } from "@/ui/client/format";
import { useRoutineRuns, useSchedules } from "@/ui/client/work";
import { t } from "@/ui/strings";
import { ScheduleForm } from "../ScheduleForm";
import { Gone, Loading } from "../RoutinePage";
import { preps } from "./dayView";
import { Recent, RunList } from "./Recent";
import { Fact, RoutineView } from "./RoutineView";
import { useCadence } from "./useCadence";
import { useRoutineActions } from "./useRoutineActions";

/** The daily prep's page, the same as any routine's. */
export function PrepPage({ id }: { id: number }) {
  const schedules = useSchedules();
  const runs = useRoutineRuns({ schedule: id });
  const router = useRouter();
  const editing = useSearchParams().get("edit") !== null;
  const cadence = useCadence();
  const relative = useRelativeTime();
  const { items, dialogs } = useRoutineActions({ onRemoved: () => router.push("/agent/schedules") });
  if (schedules.isPending) return <Loading />;
  const prep = preps(schedules.data?.schedules ?? []).find((row) => row.id === id);
  if (!prep) return <Gone />;
  const here = `/agent/schedules/prep/${id}`;
  const state = prep.enabled === false ? t("routine.paused") : prep.next_run ? t("routine.next", { when: relative(prep.next_run) }) : "";
  const recent = <Recent><RunList runs={runs.data?.runs ?? []} /></Recent>;
  return (
    <section data-page aria-label={prep.title} className="page-frame">
      {editing ? <ScheduleForm key={prep.updated ?? id} initial={prep} inPlace={{ onCancel: () => router.replace(here), below: recent }} onSaved={() => router.replace(here)} /> : (
        <RoutineView
          name={prep.title}
          items={items({ prep })}
          onEdit={() => router.replace(`${here}?edit=1`)}
          facts={
            <>
              <Fact name={t("routine.starts")}>{cadence(prep)}{state ? <span className="ml-3 text-ink-muted">{state}</span> : null}</Fact>
              <Fact name={t("routine.does")}>{prep.prompt || t("routines.prep.about")}</Fact>
            </>
          }
        >
          {recent}
        </RoutineView>
      )}
      {dialogs}
    </section>
  );
}

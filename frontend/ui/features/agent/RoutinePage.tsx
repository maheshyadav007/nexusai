"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import type { RoutineDetail } from "@/ui/client/contracts.generated";
import { useRelativeTime } from "@/ui/client/format";
import { useChecks, useRestoreRoutine, useRoutine, useRoutineSeen, useSchedules, useTriggers } from "@/ui/client/work";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { PageBar } from "@/ui/primitives/Page";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { TextLink } from "@/ui/primitives/TextLink";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import { CheckForm } from "./CheckForm";
import { ScheduleForm } from "./ScheduleForm";
import { TriggerForm } from "./TriggerForm";
import { BackToRoutines, RoutineColumn, type InPlace } from "./routines/RoutineFrame";
import { Recent, RunList } from "./routines/Recent";
import { Fact, RoutineView } from "./routines/RoutineView";
import { useStarts } from "./routines/useCadence";
import { useRoutineActions } from "./routines/useRoutineActions";

/** Its form, in place: the one it was made with. */
function EditRoutine({ detail, onDone, below }: { detail: RoutineDetail; onDone: () => void; below: ReactNode }) {
  const schedules = useSchedules();
  const triggers = useTriggers();
  const checks = useChecks();
  const { kind, ref } = detail.routine;
  const inPlace: InPlace = { detail, onCancel: onDone, below };
  const same = (item: { id?: number | string | null }) => String(item.id) === ref;
  if (kind === "time") {
    const row = schedules.data?.schedules.find(same);
    return row ? <ScheduleForm initial={row} inPlace={inPlace} onSaved={onDone} /> : <Loading />;
  }
  if (kind === "mail") {
    const row = triggers.data?.triggers.find(same);
    return row ? <TriggerForm initial={row} inPlace={inPlace} onSaved={onDone} /> : <Loading />;
  }
  const row = checks.data?.checks.find(same);
  return row ? <CheckForm initial={row} inPlace={inPlace} onSaved={onDone} /> : <Loading />;
}

export function Loading() {
  return <div className="page-frame"><PageBar title={<BackToRoutines />} /><RoutineColumn><Skeleton className="h-7 w-full" /></RoutineColumn></div>;
}

export function Gone() {
  return <div className="page-frame"><PageBar title={<BackToRoutines />} /><RoutineColumn><EmptyState icon="schedules" title={t("routine.gone")} /></RoutineColumn></div>;
}

/** One routine: when it runs, what it does and how its runs went. Its facts turn into fields where
 *  they stand (2026-12-24); the address says so, so a menu's Edit lands here too. */
export function RoutinePage({ id }: { id: number }) {
  const detail = useRoutine(id);
  const restore = useRestoreRoutine();
  const { mutate: seen } = useRoutineSeen();
  const router = useRouter();
  const toast = useToast();
  const editing = useSearchParams().get("edit") !== null;
  const relative = useRelativeTime();
  const starts = useStarts();
  const { items, dialogs } = useRoutineActions({ onRemoved: () => router.push("/agent/schedules") });
  const opened = detail.data?.routine.id;
  const latest = detail.data?.routine.last_run;
  const unseen = latest?.seen === false ? latest.id : null;
  // Opening it is looking, also when a run ends while it's open: it no longer needs them.
  useEffect(() => {
    if (opened !== undefined && unseen !== null) seen(opened);
  }, [opened, unseen, seen]);

  if (detail.isPending) return <Loading />;
  if (!detail.data) return <Gone />;
  const { routine, runs, versions } = detail.data;
  const here = `/agent/schedules/${routine.id}`;
  const [remove, rest] = [items({ routine }).at(-1) as MenuItem, items({ routine }).slice(0, -1)];
  const older = versions.slice(1).map((version) => ({ id: `v${version.version}`, label: [t("routine.version", { version: version.version, when: relative(version.time) }), version.summary].filter(Boolean).join(", "), onSelect: () => restore.mutate({ id: routine.id, version: version.version }, { onError: (error) => toast({ title: error.message, tone: "danger" }) }) }));
  const menu: MenuItem[] = [...rest, ...(older.length ? [{ id: "versions", label: t("routines.menu.versions"), icon: "retry" as const, items: older }] : []), remove];
  const given = Object.entries(routine.arguments).filter(([, value]) => value);
  const state = routine.over ? t("routines.view.over") : !routine.enabled ? t("routine.paused") : routine.next_run && routine.kind === "time" ? t(routine.skipped ? "routines.view.skipped" : "routine.next", { when: relative(routine.next_run) }) : "";
  const recent = <Recent><RunList runs={runs} /></Recent>;
  return (
    <section data-page aria-label={routine.name} className="page-frame">
      {editing ? (
        <EditRoutine key={routine.version} detail={detail.data} onDone={() => router.replace(here)} below={recent} />
      ) : (
        <RoutineView
          name={routine.name}
          items={menu}
          onEdit={() => router.replace(`${here}?edit=1`)}
          facts={
            <>
              <Fact name={t("routine.starts")}>{starts(routine)}{state ? <span className="ml-3 text-ink-muted">{state}</span> : null}</Fact>
              {routine.outcome ? <Fact name={t("routine.does")}>{routine.outcome}</Fact> : null}
              {routine.kind === "check" && !routine.outcome ? <Fact name={t("routine.does")}>{routine.trigger}</Fact> : null}
              {routine.skills.length ? <Fact name={t("routines.view.skill")}>{routine.skills.map((name, index) => <span key={name}>{index ? ", " : ""}<TextLink href={`/addons/skill/${encodeURIComponent(name)}`}>{name}</TextLink></span>)}{given.length ? <span className="ml-3 text-ink-muted">{given.map(([key, value]) => `${key}: ${value}`).join(", ")}</span> : null}</Fact> : null}
              {routine.success_check ? <Fact name={t("routine.doneWhen")}>{routine.success_check}</Fact> : null}
              {routine.avoid ? <Fact name={t("routine.avoid")}>{routine.avoid}</Fact> : null}
              {routine.deliver_to && routine.deliver_to !== "chat" ? <Fact name={t("routine.result")}>{routine.deliver_to}</Fact> : null}
              {routine.helpers.length ? <Fact name={t("routine.whoHelps")}>{routine.helpers.join(", ")}</Fact> : null}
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

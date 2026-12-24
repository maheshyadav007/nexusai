"use client";

import { useState, type ReactNode } from "react";
import type { ScheduleList, Trigger } from "@/ui/client/contracts.generated";
import { useRelativeTime } from "@/ui/client/format";
import { useUnreadAnswers } from "@/ui/client/sessions";
import { useAgentName, usePausePipeline, usePipelines, useSaveTrigger, useSetBuiltIn, useSetDefaults } from "@/ui/client/work";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { PIPELINE_TONES } from "@/ui/features/cockpit/Pipelines";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { ListRow } from "@/ui/primitives/List";
import { Turn } from "@/ui/primitives/Motion";
import { NewMark } from "@/ui/primitives/NewMark";
import { Pressable } from "@/ui/primitives/Pressable";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { Switch } from "@/ui/primitives/Switch";
import { t } from "@/ui/strings";
import { triggerSaved } from "../TriggerForm";

/** How many come with the app: its routines, its syncs and the time check. */
export function useBuiltInCount(list: ScheduleList | undefined, triggers: number) {
  const pipelines = usePipelines();
  return (pipelines.data?.pipelines.length ?? 0) + (list?.built_in?.length ?? 0) + 1 + triggers;
}

/** A routine's last result, marked new until the person opens it; the mark opens it. */
function NewResult({ routine }: { routine: number | null | undefined }) {
  const assistant = useAssistant();
  const found = (useUnreadAnswers().data?.items ?? []).find((item) => routine != null && item.routine === routine);
  if (!found) return null;
  return <Pressable onClick={() => assistant.openSession(found.session)} data-testid="routine-new" className="focus-ring mr-2 rounded-sm"><NewMark /></Pressable>;
}

export function TriggerItem({ trigger, label, onOpen }: { trigger: Trigger; label: string; onOpen: () => void }) {
  const save = useSaveTrigger();
  const on = trigger.enabled ?? true;
  return (
    <ListRow
      testid="trigger"
      state={on ? "on" : "paused"}
      title={trigger.title}
      meta={on ? label : `${label} · ${t("schedules.paused")}`}
      onOpen={onOpen}
      trailing={<Switch label={t("rules.enabled")} hideLabel checked={on} onChange={(enabled) => save.mutate(triggerSaved(trigger, enabled))} />}
    />
  );
}

/** What comes with the app: the morning brief, reading new mail, mail sync and the checks that
 * run by default. Folded away until asked for, so the page is about the person's own routines. */
export function BuiltIn({ list, count, triggers }: { list: ScheduleList; count: number; triggers: ReactNode }) {
  const pipelines = usePipelines();
  const pause = usePausePipeline();
  const defaults = useSetDefaults();
  const relative = useRelativeTime();
  const [open, setOpen] = useState(false);
  const builtIn = useSetBuiltIn();
  const name = useAgentName();
  const timeCheck = list.time_check_enabled;
  // Folded, the section still says when one of its routines has a result not yet read.
  const unread = useUnreadAnswers().data?.items ?? [];
  const fresh = unread.some((item) => (list.built_in ?? []).some((routine) => routine.routine != null && routine.routine === item.routine));
  return (
    <div className="flex flex-col gap-3">
      <h2 className="font-serif text-xl text-ink-primary">
        <Pressable aria-expanded={open} onClick={() => setOpen(!open)} className="flex items-baseline gap-2 rounded-sm px-3 text-left">
          {t("routines.section.builtIn")}
          <span className="font-sans text-md tabular-nums text-ink-muted">{count}</span>
          {fresh && !open ? <NewMark /> : null}
          <span className="self-center text-ink-muted"><Turn open={open}><Icon name="chevronRight" className="h-3 w-3" /></Turn></span>
        </Pressable>
      </h2>
      {open ? (
    <ul className="flex flex-col">
      {(list.built_in ?? []).map((routine) => (
        <ListRow
          key={routine.name}
          testid="built-in-routine"
          title={routine.title}
          meta={[routine.time ? t("routines.brief.when", { time: routine.time }) : routine.description, t("routines.doneBy", { agent: name(routine.agent) }), routine.enabled ? (routine.next_run ? t("schedules.nextIn", { when: relative(routine.next_run) }) : null) : t("schedules.paused")].filter(Boolean).join(" · ")}
          trailing={
            <>
              <NewResult routine={routine.routine} />
              <Switch label={routine.title} hideLabel checked={routine.enabled} onChange={(enabled) => builtIn.mutate({ name: routine.name, enabled })} />
            </>
          }
        />
      ))}
      {pipelines.data?.pipelines.map((row) => {
        const stopped = row.state === "stopped";
        return (
          <ListRow
            key={row.id}
            testid="pipeline"
            lead={<StatusDot tone={PIPELINE_TONES[row.state]} />}
            title={row.title}
            meta={[row.cadence, row.message || (row.last_run ? t("pipelines.lastRun", { when: relative(row.last_run) }) : null)].filter(Boolean).join(" · ")}
            trailing={row.available ? <Button variant="quiet" loading={pause.isPending} onClick={() => pause.mutate({ id: row.id, paused: !stopped })}>{t(stopped ? "pipelines.resume" : "pipelines.pause")}</Button> : null}
          />
        );
      })}
      <ListRow title={t("schedules.timeCheck")} trailing={<Switch label={t("schedules.timeCheck")} hideLabel checked={timeCheck} onChange={(time_check_enabled) => defaults.mutate({ time_check_enabled })} />} />
      {triggers}
    </ul>
      ) : null}
    </div>
  );
}


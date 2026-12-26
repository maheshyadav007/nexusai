"use client";

import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import type { RoutineRow, ScheduleRow, WakeUp } from "@/ui/client/contracts.generated";
import { useWakeUpAction } from "@/ui/client/sessions";
import { useRemoveRoutine, useRemoveSchedule, useRunPipeline, useRunRoutine, useRunSchedule, useSaveSchedule, useSetRoutineEnabled, useSkipRoutine } from "@/ui/client/work";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { useAssistantIfAny } from "@/ui/features/assistant/AssistantProvider";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import { scheduleSaved } from "../ScheduleForm";
import { useBuiltInSwitch, type BuiltIn } from "./builtIns";

export type Work = { routine: RoutineRow } | { wakeup: WakeUp } | { prep: ScheduleRow } | { builtIn: BuiltIn };

const HOME = "/agent/schedules";
/** Its own page. Every kind has one, and a click on it opens that and nothing else (2026-12-26). */
export function pageOf(of: Work): string {
  if ("wakeup" in of) return `${HOME}/wakeup/${of.wakeup.id}`;
  if ("prep" in of) return `${HOME}/prep/${of.prep.id}`;
  return "builtIn" in of ? `${HOME}/built-in/${of.builtIn.key}` : `${HOME}/${of.routine.id}`;
}

/** Opens it: its page, or for a task's wake-up the chat it's worked on in, where its steps are. */
export function useOpenWork(): (of: Work) => void {
  const router = useRouter();
  const assistant = useAssistantIfAny();
  return (of) => ("wakeup" in of && of.wakeup.task != null && assistant ? assistant.openSession(of.wakeup.session) : router.push(pageOf(of)));
}

/** What can be done with a routine, a wake-up, the daily prep or one that comes with the app, as its right-click menu, the same
 *  wherever it shows. Whatever can be taken back says so with Undo. */
export function useRoutineActions({ onRemoved }: { onRemoved?: () => void } = {}): { items: (of: Work) => MenuItem[]; dialogs: ReactNode } {
  const router = useRouter();
  const toast = useToast();
  const enable = useSetRoutineEnabled();
  const skip = useSkipRoutine();
  const run = useRunRoutine();
  const remove = useRemoveRoutine();
  const wake = useWakeUpAction();
  const savePrep = useSaveSchedule();
  const runPrep = useRunSchedule();
  const removePrep = useRemoveSchedule();
  const turn = useBuiltInSwitch();
  const sync = useRunPipeline();
  // Its name stays while the dialog fades out.
  const [asked, setAsked] = useState<{ name: string; remove: () => void } | null>(null);
  const [open, setOpen] = useState(false);

  const failed = { onError: (error: Error) => toast({ title: error.message, tone: "danger" as const }) };
  const said = (title: string, undo?: () => void) => ({ ...failed, onSuccess: () => toast({ title, ...(undo ? { action: { label: t("wakeup.undo"), run: undo } } : {}) }) });
  const removed = { ...failed, onSuccess: () => { setOpen(false); onRemoved?.(); } };
  const ask = (name: string, go: () => void) => { setAsked({ name, remove: go }); setOpen(true); };
  const edit = (of: Work): MenuItem => ({ id: "edit", label: t("routines.menu.edit"), icon: "edit", onSelect: () => router.push(`${pageOf(of)}?edit=1`) });
  const now = (onSelect: () => void): MenuItem => ({ id: "run", label: t("routine.runNow"), icon: "play", onSelect });
  const pause = (on: boolean, onSelect: () => void): MenuItem => ({ id: "pause", label: t(on ? "routines.menu.pause" : "routines.menu.resume"), icon: on ? "pause" : "play", onSelect });
  const gone = (label: string, onSelect: () => void): MenuItem => ({ id: "remove", label, icon: "trash", danger: true, divider: true, onSelect });

  const ofRoutine = (routine: RoutineRow): MenuItem[] => {
    const { id, name, enabled } = routine;
    const setOn = (on: boolean) => enable.mutate({ id, enabled: on }, said(t(on ? "routines.said.resumed" : "routines.said.paused", { name }), () => enable.mutate({ id, enabled: !on }, failed)));
    const setSkip = (on: boolean) => skip.mutate({ id, skip: on }, said(t(on ? "routines.said.skipped" : "routines.said.unskipped", { name }), () => skip.mutate({ id, skip: !on }, failed)));
    return [
      edit({ routine }),
      // New mail is what a mail routine runs on, so there's nothing to run it on by hand.
      ...(routine.kind === "mail" ? [] : [now(() => run.mutate(id, failed))]),
      ...(routine.kind === "time" && enabled && routine.repeats !== false ? [{ id: "skip", label: t(routine.skipped ? "routines.menu.unskip" : "routines.menu.skip"), icon: "skipNext" as const, onSelect: () => setSkip(!routine.skipped) }] : []),
      ...(routine.over ? [] : [pause(enabled, () => setOn(!enabled))]),
      gone(t("routine.remove"), () => ask(name, () => remove.mutate(id, removed))),
    ];
  };
  const ofWakeUp = (wakeup: WakeUp): MenuItem[] => {
    const { id, status } = wakeup;
    const waits = status === "waiting" || status === "queued" || status === "missed";
    if (!waits && status !== "failed") return [];
    // Its time is the task's, which is changed there.
    if (wakeup.task != null) return [now(() => wake.mutate({ action: "runNow", id }, failed))];
    return [
      ...(waits ? [edit({ wakeup })] : []),
      now(() => wake.mutate({ action: "runNow", id }, failed)),
      ...(waits ? [gone(t("wakeup.cancel"), () => wake.mutate({ action: "cancel", id }, status === "missed" ? { ...failed, onSuccess: () => onRemoved?.() } : { ...failed, onSuccess: () => { toast({ title: t("wakeup.cancelled"), action: { label: t("wakeup.undo"), run: () => wake.mutate({ action: "undo", id }, failed) } }); onRemoved?.(); } }))] : []),
    ];
  };
  const ofPrep = (prep: ScheduleRow): MenuItem[] => {
    const id = prep.id as number;
    const on = prep.enabled !== false;
    const setOn = (next: boolean) => savePrep.mutate(scheduleSaved(prep, next), said(t(next ? "routines.said.resumed" : "routines.said.paused", { name: prep.title }), () => savePrep.mutate(scheduleSaved(prep, !next), failed)));
    return [
      edit({ prep }),
      now(() => runPrep.mutate(id, failed)),
      pause(on, () => setOn(!on)),
      gone(t("routine.remove"), () => ask(prep.title, () => removePrep.mutate(id, removed))),
    ];
  };
  // It comes with the app, so it can be stopped but not removed.
  const ofBuiltIn = (builtIn: BuiltIn): MenuItem[] => {
    const { key, name, schedule, pipeline, enabled, available } = builtIn;
    const setOn = (on: boolean) => turn(builtIn, on, said(t(on ? "routines.said.resumed" : "routines.said.paused", { name }), () => turn(builtIn, !on, failed)));
    return [
      ...(builtIn.editable ? [edit({ builtIn })] : []),
      ...(schedule !== null ? [now(() => runPrep.mutate(schedule, failed))] : []),
      ...(pipeline && available ? [now(() => sync.mutate(key, failed))] : []),
      ...(available ? [pause(enabled, () => setOn(!enabled))] : []),
    ];
  };
  const dialogs = (
    <Dialog title={t("routines.remove.title", { name: asked?.name ?? "" })} description={t("routines.remove.body")} open={open} onOpenChange={setOpen}>
      <div className="flex justify-end gap-2">
        <Button variant="quiet" onClick={() => setOpen(false)}>{t("routine.cancel")}</Button>
        <Button variant="danger" loading={remove.isPending || removePrep.isPending} onClick={() => asked?.remove()}>{t("routine.remove")}</Button>
      </div>
    </Dialog>
  );
  return { items: (of) => ("routine" in of ? ofRoutine(of.routine) : "wakeup" in of ? ofWakeUp(of.wakeup)  : "builtIn" in of ? ofBuiltIn(of.builtIn) : ofPrep(of.prep)), dialogs };
}

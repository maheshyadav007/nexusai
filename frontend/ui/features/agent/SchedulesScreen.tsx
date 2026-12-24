"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import type { DayMark, Trigger } from "@/ui/client/contracts.generated";
import { isoDay, useNow } from "@/ui/client/clock";
import { useHour, useRunTime } from "@/ui/client/format";
import { useAllWakeUps, useWakeUpAction } from "@/ui/client/sessions";
import { useAgentName, useChecks, useRoutineDay, useRoutines, useSchedules, useTriggers } from "@/ui/client/work";
import { AskAgent } from "@/ui/features/agent/AskAgent";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { DayRuler, type RulerTone } from "@/ui/primitives/DayRuler";
import { Dialog } from "@/ui/primitives/Dialog";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { ListRow } from "@/ui/primitives/List";
import { Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Pressable } from "@/ui/primitives/Pressable";
import { Segmented } from "@/ui/primitives/Segmented";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t } from "@/ui/strings";
import { TEMPLATES, type Template } from "./ScheduleForm";
import { TriggerForm } from "./TriggerForm";
import { AllRoutines } from "./routines/AllRoutines";
import { BuiltIn, TriggerItem, useBuiltInCount } from "./routines/BuiltIn";
import { DaySections, Section, pausedWords, useOpenItem } from "./routines/DaySections";
import { NewRoutine } from "./routines/NewRoutine";
import { PrepDetails } from "./routines/PrepDetails";
import { columnsOf, dayView, nextOf, partOfDay, preps } from "./routines/dayView";
import { useCadence } from "./routines/useCadence";
import { useRoutineActions } from "./routines/useRoutineActions";

type Open = { schedule: number } | { trigger: string } | { create: Template | null };
type Shown = "day" | "all";
const HOURS = [0, 6, 12, 18, 24];
const HERE = "/agent/schedules";

function Starters({ onPick }: { onPick: (template: Template) => void }) {
  const cadence = useCadence();
  return (
    <Section title={t("routines.start")} end={<AskAgent context={[]} title={t("schedules.ask.title")} label={t("schedules.ask")} />}>
      <ul className="flex flex-col">
        {TEMPLATES.map((item) => <ListRow key={item.title} plain testid="routine-starter" title={t(item.title)} trailing={<span className="text-md tabular-nums text-ink-muted">{cadence(item)}</span>} onOpen={() => onPick(item)} />)}
      </ul>
    </Section>
  );
}

/** Everything that runs by itself: a day at a time, or all of it by name. Routines, the wake-ups
 *  set in chats and what waits for a mail or a message are one list (2026-12-24). */
export function SchedulesScreen() {
  const router = useRouter();
  const shown: Shown = useSearchParams().get("view") === "all" ? "all" : "day";
  const now = useNow();
  const schedules = useSchedules();
  const routines = useRoutines();
  const triggers = useTriggers();
  const checks = useChecks();
  const wakeups = useAllWakeUps();
  const day = useRoutineDay(isoDay(new Date(now)));
  const assistant = useAssistant();
  const wake = useWakeUpAction();
  const hour = useHour();
  const time = useRunTime();
  const mailAgent = useAgentName()("mail");
  const [open, setOpen] = useState<Open | null>(null);
  const openPrep = (id: number) => setOpen({ schedule: id });
  const openItem = useOpenItem(openPrep);
  const { items, dialogs } = useRoutineActions({ onEditPrep: openPrep });

  const rows = useMemo(() => schedules.data?.schedules ?? [], [schedules.data]);
  const kept = useMemo(() => routines.data?.routines ?? [], [routines.data]);
  const waiting = useMemo(() => wakeups.data?.wakeups ?? [], [wakeups.data]);
  // The daily prep is the Brief writer's, so the day doesn't know it; its next run goes on the ruler here.
  const marks = useMemo(() => {
    const today = new Date(now).toDateString();
    const prep = preps(rows).filter((row) => row.enabled !== false && row.next_run && new Date(row.next_run).toDateString() === today).map((row): DayMark => ({ time: row.next_run as string, state: "upcoming", name: row.title }));
    return [...(day.data?.marks ?? []), ...prep];
  }, [day.data, rows, now]);
  const view = useMemo(() => dayView({ routines: kept, wakeups: waiting, schedules: rows, checks: checks.data?.checks ?? [], marks, now }), [kept, waiting, rows, checks.data, marks, now]);
  const next = nextOf(view);
  const nextToday = next && view.today.includes(next) ? next : undefined;

  const triggerRows = triggers.data?.triggers ?? [];
  const mailTriggers = triggerRows.filter((trigger) => trigger.kind === "mail");
  const builtIn = useBuiltInCount(schedules.data, mailTriggers.length);
  const editingPrep = open && "schedule" in open ? rows.find((row) => row.id === open.schedule) : undefined;
  const editingTrigger = open && "trigger" in open ? triggerRows.find((row) => row.id === open.trigger) : undefined;
  const close = () => setOpen(null);
  const show = (value: Shown) => router.replace(value === "all" ? `${HERE}?view=all` : HERE, { scroll: false });

  const asked = [schedules, routines, triggers, wakeups, day];
  const failed = asked.find((one) => one.isError);
  const ready = asked.every((one) => one.data);
  const empty = ready && !kept.length && !waiting.length && !preps(rows).length;

  const tone = (mark: DayMark): RulerTone => (mark.state === "problem" ? "problem" : mark.state === "upcoming" ? (nextToday?.at && Date.parse(mark.time) === Date.parse(nextToday.at) ? "next" : "ahead") : "past");
  const openMark = (mark: DayMark) => {
    if (mark.wakeup && mark.state === "problem") wake.mutate({ action: "seen", id: mark.wakeup });
    if (mark.session) assistant.openSession(mark.session);
    else if (mark.routine) router.push(`${HERE}/${mark.routine}`);
  };
  const summary = [view.done.length ? t("routines.done", { count: view.done.length }) : "", nextToday?.at ? t("routines.ruler.next", { name: nextToday.name, when: time(nextToday.at) }) : ""].filter(Boolean).join(", ");
  return (
    <Page label={t("nav.schedules")}>
      <PageHeader
        title={t("nav.schedules")}
        action={
          <>
            <Segmented hideLabel label={t("routines.view")} value={shown} options={[{ value: "day", label: t("routines.view.day") }, { value: "all", label: t("routines.view.all") }]} onChange={show} />
            <IconButton icon="add" label={t("schedules.ask.title")} onClick={() => setOpen({ create: null })} />
          </>
        }
      />
      <div className="mx-auto flex w-full max-w-reading flex-col gap-5">
        {failed ? <ErrorState title={t("schedules.error")} onRetry={() => asked.forEach((one) => { if (one.isError) void one.refetch(); })} /> : null}
        {!ready && !failed ? <><Skeleton className="h-ruler w-full" /><Skeleton className="h-6 w-full" /><Skeleton className="h-6 w-full" /></> : null}
        {ready && shown === "day" ? (
          <>
            <DayRuler
              label={summary ? t("routines.ruler", { summary }) : t("routines.section.today")}
              now={partOfDay(now)}
              nowLabel={t("routines.now")}
              next={nextToday?.at ? partOfDay(nextToday.at) : null}
              columns={columnsOf(marks).map(({ at, marks: stack }) => ({ at, marks: stack.map((mark, index) => ({ id: `${mark.time}-${mark.routine ?? mark.wakeup ?? "prep"}-${index}`, tone: tone(mark), label: `${time(mark.time)}  ${mark.name}`, onOpen: () => openMark(mark) })) }))}
              hours={HOURS.map((value) => { const said = hour(value); return value === 12 && said.startsWith("12") && !said.includes(":") ? t("routines.noon") : said; })}
            />
            {empty ? <Starters onPick={(template) => setOpen({ create: template })} /> : <DaySections view={view} next={next} items={items} onOpen={openItem} />}
            <div className="flex gap-5 px-3">
              {view.paused ? <Pressable onClick={() => show("all")} className="rounded-sm text-md tabular-nums text-ink-muted hover:text-ink-primary">{pausedWords(view.paused)}</Pressable> : null}
              <Pressable onClick={() => show("all")} className="rounded-sm text-md tabular-nums text-ink-muted hover:text-ink-primary">{t("routines.builtInCount", { count: builtIn })}</Pressable>
            </div>
          </>
        ) : null}
        {ready && shown === "all" ? (
          <AllRoutines
            routines={kept}
            wakeups={waiting}
            preps={preps(rows)}
            items={items}
            onOpenPrep={openPrep}
            builtIn={schedules.data ? <BuiltIn list={schedules.data} count={builtIn} triggers={mailTriggers.map((trigger: Trigger) => <TriggerItem key={trigger.id} trigger={trigger} label={t("triggers.builtIn", { agent: mailAgent })} onOpen={() => setOpen({ trigger: trigger.id })} />)} /> : null}
          />
        ) : null}
      </div>
      <Dialog title={editingPrep?.title ?? editingTrigger?.title ?? t("schedules.new")} shape="drawer" open={open !== null} onOpenChange={(on) => (on ? null : close())}>
        <div className="-mx-5 min-h-0 flex-1 overflow-y-auto px-5 pb-5">
          {editingPrep ? <PrepDetails row={editingPrep} onDone={close} /> : null}
          {editingTrigger ? <TriggerForm key={editingTrigger.id} initial={editingTrigger} onSaved={close} /> : null}
          {open && "create" in open ? <NewRoutine template={open.create} onTemplate={(template) => setOpen({ create: template })} onDone={close} /> : null}
        </div>
      </Dialog>
      {dialogs}
    </Page>
  );
}

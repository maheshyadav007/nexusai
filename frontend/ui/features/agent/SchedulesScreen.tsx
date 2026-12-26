"use client";

import { useState } from "react";
import { useNow } from "@/ui/client/clock";
import { useFinishedWakeUps } from "@/ui/client/sessions";
import { AskAgent } from "@/ui/features/agent/AskAgent";
import { Dialog } from "@/ui/primitives/Dialog";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { ListRow } from "@/ui/primitives/List";
import { Menu } from "@/ui/primitives/Menu";
import { HeaderSearch, Page, PageHeader } from "@/ui/primitives/Page";
import { Section, useRemembered } from "@/ui/primitives/Section";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t } from "@/ui/strings";
import { TEMPLATES, type Template } from "./ScheduleForm";
import { NewRoutine } from "./routines/NewRoutine";
import { RoutineList, WORTH_A_SEARCH } from "./routines/RoutineList";
import { preps } from "./routines/dayView";
import { useCadence } from "./routines/useCadence";
import { useDay } from "./routines/useDay";
import { useRoutineActions } from "./routines/useRoutineActions";

type Open = { create: Template | null };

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

/** Everything that runs by itself, on one page: routines, the wake-ups set in chats, what waits for
 *  a mail or a message, and what comes with the app (one page 2026-12-25; it was a day and a list). */
export function SchedulesScreen() {
  const now = useNow();
  const { view, next, rows, kept, waiting, schedules, asked } = useDay(now);
  const [completed, setCompleted] = useRemembered("routines.completed", false);
  const finished = useFinishedWakeUps(completed);
  const [words, setWords] = useState("");
  const [open, setOpen] = useState<Open | null>(null);
  const { items, dialogs } = useRoutineActions();

  const close = () => setOpen(null);

  const failed = asked.find((one) => one.isError);
  const ready = asked.every((one) => one.data);
  const daily = preps(rows);
  const count = kept.length + waiting.length + daily.length;
  return (
    <Page label={t("nav.schedules")}>
      <PageHeader
        title={t("nav.schedules")}
        action={
          <>
            {count >= WORTH_A_SEARCH ? <HeaderSearch label={t("routines.find")} value={words} onChange={setWords} /> : null}
            <Menu label={t("routines.options")} trigger={<IconButton icon="settings" label={t("routines.options")} />} items={[{ id: "done", label: t("routines.options.done"), checked: completed, onSelect: () => setCompleted(!completed) }]} />
            <IconButton icon="add" label={t("schedules.ask.title")} onClick={() => setOpen({ create: null })} />
          </>
        }
      />
      <div className="mx-auto flex w-full max-w-reading flex-col gap-5">
        {failed ? <ErrorState title={t("schedules.error")} onRetry={() => asked.forEach((one) => { if (one.isError) void one.refetch(); })} /> : null}
        {!ready && !failed ? <><Skeleton className="h-6 w-full" /><Skeleton className="h-6 w-full" /><Skeleton className="h-6 w-full" /></> : null}
        {ready && !count ? <Starters onPick={(template) => setOpen({ create: template })} /> : null}
        {ready && schedules.data ? (
          <RoutineList
            now={now}
            needs={view.needs}
            next={next}
            routines={kept}
            wakeups={waiting}
            finished={completed ? (finished.data?.wakeups ?? []) : null}
            preps={daily}
            schedules={schedules.data}
            words={words}
            items={items}
          />
        ) : null}
      </div>
      <Dialog title={t("schedules.new")} shape="drawer" open={open !== null} onOpenChange={(on) => (on ? null : close())}>
        <div className="-mx-5 min-h-0 flex-1 overflow-y-auto px-5 pb-5">
          {open ? <NewRoutine template={open.create} onTemplate={(template) => setOpen({ create: template })} onDone={close} /> : null}
        </div>
      </Dialog>
      {dialogs}
    </Page>
  );
}

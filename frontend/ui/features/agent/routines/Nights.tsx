"use client";

import { useState } from "react";
import type { NightNote, NightRun } from "@/ui/client/contracts.generated";
import { useMemory, useRunSchedule } from "@/ui/client/work";
import { SessionLink } from "@/ui/features/assistant/SessionLink";
import { useUndoMemory } from "@/ui/features/assistant/useUndoMemory";
import { Icon } from "@/ui/icons";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Reveal, Turn } from "@/ui/primitives/Motion";
import { Pressable } from "@/ui/primitives/Pressable";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import type { BuiltIn } from "./builtIns";
import { NoRuns, RunTime } from "./Recent";
import { Fact } from "./RoutineView";
import { nightWord } from "./nightWord";

function Learned({ notes }: { notes: readonly NightNote[] }) {
  const memory = useMemory();
  const undoing = useUndoMemory();
  return (
    <>
      <ul className="flex flex-col gap-2">
        {notes.map((note) => {
          const row = note.can_undo === false ? undefined : memory.data?.rows.find((one) => one.id === note.id);
          return (
            <li key={note.id} data-testid="night-note" className="group flex items-start gap-3 text-md text-ink-secondary">
              <span className="min-w-0 flex-1 break-words">{note.text}</span>
              {note.suggested ? <span className="shrink-0 text-sm text-ink-muted">{t("routines.night.suggestion")}</span> : null}
              {row ? <Pressable aria-label={t("routines.night.undo", { note: note.text })} disabled={undoing.pending} onClick={() => undoing.undo(row, note.before ?? null)} className="focus-ring shrink-0 rounded-sm text-accent-default underline underline-offset-2 opacity-0 transition-opacity duration-fast hover:text-accent-hover focus-visible:opacity-100 group-hover:opacity-100 disabled:opacity-60">{t("saved.undo")}</Pressable> : null}
            </li>
          );
        })}
      </ul>
      {undoing.failed ? <p role="alert" className="text-sm text-status-danger">{t("routines.night.failed")}</p> : null}
    </>
  );
}

function Took({ night }: { night: NightRun }) {
  if (!night.finished) return null;
  const seconds = Math.max(1, Math.round((Date.parse(night.finished) - Date.parse(night.time)) / 1000));
  return <Fact name={t("routines.night.took")}>{seconds < 60 ? t("resources.seconds", { count: seconds }) : t("resources.minutes", { count: Math.round(seconds / 60) })}</Fact>;
}

/** One run, like any routine's: when and how it went, opening to what it did. */
function Night({ night, first, schedule }: { night: NightRun; first: boolean; schedule: number | null }) {
  const run = useRunSchedule();
  const toast = useToast();
  const [open, setOpen] = useState(first);
  const { notes = [], chats = [], read = 0, tidied = 0 } = night;
  const failed = night.state === "failed";
  const items: MenuItem[] = failed && schedule !== null ? [{ id: "again", label: t("routine.run.again"), icon: "play", onSelect: () => run.mutate(schedule, { onError: (error) => toast({ title: error.message, tone: "danger" }) }) }] : [];
  return (
    <li data-testid="night" className="flex flex-col">
      <ContextMenu items={items}>
        <Pressable aria-expanded={open} onClick={() => setOpen(!open)} className="flex min-h-control items-center gap-3 rounded-lg px-3 text-left text-md transition-colors duration-fast hover:bg-surface-raised hover:shadow-raised data-[state=open]:bg-surface-raised">
          <span className="w-day shrink-0"><RunTime time={night.time} /></span>
          <span className={`min-w-0 flex-1 truncate ${failed ? "font-medium text-status-warning" : "text-ink-primary"}`}>{nightWord(night)}</span>
          <span className="text-ink-muted"><Turn open={open}><Icon name="chevronRight" className="h-3 w-3" /></Turn></span>
        </Pressable>
      </ContextMenu>
      <Reveal open={open}>
        <div className="flex flex-col gap-4 px-3 pb-4 pt-2">
          {failed && night.error ? <p className="break-words text-md text-status-warning">{night.error}</p> : null}
          {notes.length ? <Learned notes={notes} /> : null}
          <dl className="flex flex-col gap-2">
            {read ? <Fact name={t("routines.night.read")}>{t("routines.night.items", { count: read })}</Fact> : null}
            {chats.length ? (
              <Fact name={t("routines.night.chats")}>
                <ul className="flex flex-col gap-1">{chats.map((chat) => <li key={chat.session}><SessionLink session={chat.session}>{chat.title}</SessionLink></li>)}</ul>
              </Fact>
            ) : null}
            {tidied ? <Fact name={t("routines.night.tidied")}>{t("routines.night.notes", { count: tidied })}</Fact> : null}
            <Took night={night} />
          </dl>
        </div>
      </Reveal>
    </li>
  );
}

/** The night shift's runs, newest first: what each read, learned and tidied. */
export function NightRuns({ row }: { row: BuiltIn }) {
  const nights = row.nights ?? [];
  if (!nights.length) return <NoRuns />;
  return <ul className="flex flex-col">{nights.map((night, index) => <Night key={night.id} night={night} first={index === 0} schedule={row.schedule} />)}</ul>;
}

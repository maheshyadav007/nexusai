"use client";

import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import type { DayMark } from "@/ui/client/contracts.generated";
import { useRunTime } from "@/ui/client/format";
import { useUnreadAnswers, useWakeUpAction } from "@/ui/client/sessions";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { Icon } from "@/ui/icons";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { ListRow } from "@/ui/primitives/List";
import { Turn } from "@/ui/primitives/Motion";
import { NewMark } from "@/ui/primitives/NewMark";
import { Pressable } from "@/ui/primitives/Pressable";
import { t, tn, type StringKey } from "@/ui/strings";
import type { DayItem, DayView } from "./dayView";
import { pageOf, type Work } from "./useRoutineActions";

const FIRST = 5;

/** `heading` wraps the title, such as in a right-click menu. */
export function Section({ title, count, end, heading, children }: { title: string; count?: number; end?: ReactNode; heading?: (title: ReactNode) => ReactNode; children: ReactNode }) {
  const name = (
    <h2 className="flex items-baseline gap-2 font-serif text-xl text-ink-primary">
      {title}
      {count === undefined ? null : <span className="font-sans text-md tabular-nums text-ink-muted">{count}</span>}
    </h2>
  );
  return (
    <section aria-label={title} className="flex flex-col gap-1">
      <div className="flex min-h-control items-center justify-between gap-3 px-3">
        {heading ? heading(name) : name}
        {end}
      </div>
      {children}
    </section>
  );
}

export function Fold({ open, onToggle, children }: { open: boolean; onToggle: () => void; children: ReactNode }) {
  return (
    <Pressable aria-expanded={open} onClick={onToggle} className="flex h-control items-center gap-2 rounded-md text-md tabular-nums text-ink-muted transition-colors duration-fast hover:text-ink-primary">
      {children}
      <Turn open={open}><Icon name="chevronRight" className="h-3 w-3" /></Turn>
    </Pressable>
  );
}

/** The first few rows, the rest behind one line. */
export function Folded<T>({ rows, first = FIRST, indent = false, children }: { rows: readonly T[]; first?: number; indent?: boolean; children: (row: T) => ReactNode }) {
  const [open, setOpen] = useState(false);
  // One hidden row would take the line that hides it.
  const rest = rows.length - first > 1 ? rows.length - first : 0;
  return (
    <>
      <ul className="flex flex-col">{(open || !rest ? rows : rows.slice(0, first)).map(children)}</ul>
      {rest ? (
        <div className="flex gap-3 px-3">
          {indent ? <span className="w-day shrink-0" /> : null}
          <Fold open={open} onToggle={() => setOpen(!open)}>{open ? t("routines.fewer") : t("routines.more", { count: rest })}</Fold>
        </div>
      ) : null}
    </>
  );
}

const Time = ({ children, tone = "text-ink-muted" }: { children: ReactNode; tone?: string }) => <span className={`w-full text-left text-md tabular-nums ${tone}`}>{children}</span>;
const Quiet = ({ children }: { children: ReactNode }) => <span className="ml-3 text-ink-muted">{children}</span>;

const WORDS: Partial<Record<DayItem["state"], StringKey>> = { failed: "routines.state.failed", missed: "routines.state.missed", down: "routines.state.down", running: "routines.state.running", queued: "routines.state.queued" };

function chatOf(item: DayItem) {
  return "wakeup" in item.of ? (item.of.wakeup.chat ?? "") : "";
}

export function useOpenItem(onOpenPrep: (id: number) => void) {
  const assistant = useAssistant();
  const router = useRouter();
  const wake = useWakeUpAction();
  return (item: DayItem) => {
    // A wake-up is its chat; a routine is its own page, or the chat it's running in.
    if ("wakeup" in item.of) {
      assistant.openSession(item.of.wakeup.session);
      if (item.state === "failed") wake.mutate({ action: "seen", id: item.of.wakeup.id });
    } else if (item.state === "running" && item.session) assistant.openSession(item.session);
    else if ("prep" in item.of) onOpenPrep(item.of.prep.id as number);
    else router.push(pageOf(item.of) as string);
  };
}

function ItemRow({ item, next, items, onOpen }: { item: DayItem; next: boolean; items: MenuItem[]; onOpen: () => void }) {
  const time = useRunTime();
  const needs = item.state === "failed" || item.state === "missed" || item.state === "asks" || item.state === "down";
  const word = WORDS[item.state];
  const chat = chatOf(item);
  const end = item.state === "waiting" ? <span className="max-w-field-wide truncate text-md text-ink-muted" title={item.waits}>{item.waits}</span>
    : word ? <span className={`text-md ${needs ? "font-medium text-status-warning" : "text-ink-primary"}`}>{t(word)}</span>
    : needs ? null
    : chat ? <span className="max-w-field truncate text-md text-ink-muted" title={chat}>{chat}</span>
    : "wakeup" in item.of || ("routine" in item.of && item.of.routine.repeats === false) ? null
    : <Icon name="repeat" className="h-4 w-4 text-ink-muted" />;
  const lead = item.icon ? <span className="w-full"><Icon name={item.icon} className="h-4 w-4 text-ink-muted" /></span>
    : <Time tone={needs ? "font-medium text-status-warning" : next ? "font-medium text-time-now" : "text-ink-muted"}>{item.at ? time(item.at) : ""}</Time>;
  return (
    <ContextMenu items={items}>
      <ListRow plain testid={"wakeup" in item.of ? "wakeup-row" : "routine-row"} leadWidth="day" lead={lead} onOpen={onOpen} title={<>{item.name}{item.reason ? <Quiet>{item.reason}</Quiet> : null}</>} trailing={end} />
    </ContextMenu>
  );
}

export function DoneRows({ marks }: { marks: readonly DayMark[] }) {
  const time = useRunTime();
  const assistant = useAssistant();
  const unread = new Set((useUnreadAnswers().data?.items ?? []).map((item) => item.session));
  return (
    <ul data-testid="routines-done" className="flex flex-col">
      {marks.map((mark) => {
        const { session } = mark;
        const said = mark.summary || (mark.result === "nothing_new" ? t("routine.result.nothing_new") : "");
        return (
          <ListRow key={`${mark.run ?? mark.wakeup}-${mark.time}`} plain testid="done-row" leadWidth="day" lead={<Time>{time(mark.time)}</Time>} title={<>{mark.name}{said ? <Quiet>{said}</Quiet> : null}</>} trailing={session && unread.has(session) ? <NewMark /> : null} {...(session ? { onOpen: () => assistant.openSession(session) } : {})} />
        );
      })}
    </ul>
  );
}

/** Needs you, Today, Later and Waiting, each only while it has something. Today always shows, so
 *  a quiet day says so. */
export function DaySections({ view, next, items, onOpen }: { view: DayView; next: DayItem | undefined; items: (of: Work) => MenuItem[]; onOpen: (item: DayItem) => void }) {
  const [done, setDone] = useState(false);
  const row = (item: DayItem) => <ItemRow key={item.key} item={item} next={item === next} items={items(item.of)} onOpen={() => onOpen(item)} />;
  return (
    <>
      {view.needs.length ? <Section title={t("routines.section.needs")}><Folded rows={view.needs} indent>{row}</Folded></Section> : null}
      <Section title={t("routines.section.today")} end={view.done.length ? <Fold open={done} onToggle={() => setDone(!done)}>{t("routines.done", { count: view.done.length })}</Fold> : null}>
        {done ? <DoneRows marks={view.done} /> : null}
        {view.today.length ? <Folded rows={view.today} indent>{row}</Folded> : <p className="px-3 py-2 text-md text-ink-muted">{t(view.done.length || view.needs.length ? "routines.today.finished" : "routines.today.none")}</p>}
      </Section>
      {view.later.length ? <Section title={t("routines.section.later")}><Folded rows={view.later} indent>{row}</Folded></Section> : null}
      {view.waiting.length ? <Section title={t("routines.section.waiting")}><Folded rows={view.waiting} indent>{row}</Folded></Section> : null}
    </>
  );
}

export const pausedWords = (count: number) => tn("routines.pausedCount", count);

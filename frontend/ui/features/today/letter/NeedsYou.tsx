"use client";

import { useEffect, useState, useSyncExternalStore, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import type { BriefLine, MatterRow, SourceRef } from "@/ui/client/contracts.generated";
import { useTimeOnly } from "@/ui/client/format";
import { useDismissChecklist } from "@/ui/client/onboarding";
import { useWakeUpAction } from "@/ui/client/sessions";
import { useMatterList, useMatterReopen, useMatterUndismiss, useRoutineSeen, useTickBriefLine } from "@/ui/client/work";
import type { DayItem } from "@/ui/features/agent/routines/dayView";
import { Markdown } from "@/ui/features/assistant/Markdown";
import { fullHref, mailSource } from "@/ui/features/sources/kinds";
import { Icon } from "@/ui/icons";
import { Button, ButtonLink } from "@/ui/primitives/Button";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Reveal, Tick } from "@/ui/primitives/Motion";
import { Pressable } from "@/ui/primitives/Pressable";
import { TextLink } from "@/ui/primitives/TextLink";
import { useToast } from "@/ui/primitives/Toast";
import { t, type StringKey } from "@/ui/strings";
import { SetupRing, SORTING, useSetup, type SetupStep } from "../FinishSetup";
import { useMatterActions } from "../matters/matterActions";
import { matterHref, useMatterDoneWithUndo } from "../matters/parts";
import { More } from "./More";
import { CLOSED, plainOf, planOf, type Need } from "./needs";

// How long a line stays, crossed out, before it leaves.
const UNDO_MS = 10_000;
// An opened list fills a small screen; past that it's the other page's.
const OPENED = 10;
const TALL = "(min-height: 900px)";
const settled = (line: BriefLine, now: number) => CLOSED.has(line.mark ?? "") && Boolean(line.at) && now - new Date(line.at ?? "").getTime() > UNDO_MS;

/** Four lines on a small window, five on a big one. */
function useShown(): number {
  const tall = useSyncExternalStore(
    (changed) => { const query = window.matchMedia(TALL); query.addEventListener("change", changed); return () => query.removeEventListener("change", changed); },
    () => window.matchMedia(TALL).matches,
    () => false,
  );
  return tall ? 5 : 4;
}

/** One line: its circle, the sentence, and what it asks for. A click anywhere opens it. */
function Line({ title, done = false, testid, mark, items = [], onTick, onOpen, action, meta, hint, lead, children }: { title: string; /** In the circle's place, for a line that isn't ticked off. */ lead?: ReactNode; /** More about it, on hover: it takes no room beside the words. */ hint?: string | undefined; done?: boolean; testid: string; mark?: string | undefined; items?: readonly MenuItem[]; onTick?: (() => void) | undefined; onOpen?: (() => void) | undefined; action?: ReactNode; meta?: ReactNode; children: ReactNode }) {
  return (
    <ContextMenu items={done ? [] : items}>
      <li
        data-testid={testid}
        data-mark={mark}
        title={hint}
        onClick={onOpen ? (event) => { if (!(event.target as HTMLElement).closest("a, button, [role=menu]")) onOpen(); } : undefined}
        className={`group -mx-3 flex items-start gap-4 rounded-md px-3 py-3 transition-colors duration-fast hover:bg-hover data-[state=open]:bg-hover ${onOpen ? "cursor-pointer" : ""}`}
      >
        {/* As tall as one line of the sentence, so the circle and what it asks for sit on its first. */}
        <span className="letter-line flex w-4 shrink-0 items-center">{onTick ? (
          <Pressable role="checkbox" aria-checked={done} aria-label={t("today.needs.tick", { title })} onClick={onTick} className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border transition-colors duration-fast ${done ? "border-ink-primary bg-ink-primary text-ink-inverse" : "border-line-strong hover:border-ink-primary"}`}>
            {done ? <Tick><Icon name="check" className="h-3 w-3" /></Tick> : null}
          </Pressable>
        ) : <span aria-hidden className="w-4">{lead}</span>}</span>
        <div data-done={done} className="pen font-letter min-w-0 flex-1">{children}</div>
        <span className="letter-line flex min-w-seal shrink-0 items-center text-md text-ink-muted">
          {meta ? <span data-testid="line-meta" className="opacity-0 transition-opacity duration-fast group-focus-within:opacity-100 group-hover:opacity-100">{meta}</span> : null}
          {done ? null : action}
        </span>
      </li>
    </ContextMenu>
  );
}

const ACTION = "rounded-sm text-ink-muted no-underline hover:text-ink-primary hover:underline";

interface BriefRowProps {
  line: BriefLine;
  says?: boolean | undefined;
  /** The brief it's in, for a line with no matter to finish. */
  artifact: number | null | undefined;
  sources: SourceRef[];
}

function BriefRow({ row, ...rest }: BriefRowProps & { row: MatterRow | undefined }) {
  return row ? <MatterBriefRow row={row} {...rest} /> : <PlainBriefRow {...rest} />;
}

function MatterBriefRow({ row, ...rest }: BriefRowProps & { row: MatterRow }) {
  return <PlainBriefRow row={row} items={useMatterActions(row)} {...rest} />;
}

/** Every line can be ticked: with a matter it finishes that, open or not (mail that only informs leaves
 *  nothing open in it), and without one the line itself is ticked off. */
function PlainBriefRow({ line, says, artifact, row, items = [], sources }: BriefRowProps & { row?: MatterRow; items?: readonly MenuItem[] }) {
  const router = useRouter();
  const time = useTimeOnly();
  const finish = useMatterDoneWithUndo();
  const reopen = useMatterReopen();
  const undismiss = useMatterUndismiss();
  const tickLine = useTickBriefLine();
  const toast = useToast();
  const closed = CLOSED.has(line.mark ?? "");
  const { matter } = line;
  const title = row?.title ?? plainOf(line.text);
  const open = matter != null && !closed ? () => router.push(matterHref(matter)) : undefined;
  const tickOff = (id: number, done: boolean) => tickLine.mutate({ artifact: id, text: line.text, done }, {
    onSuccess: () => { if (done) toast({ title: t("matters.done.toast.none"), description: title, action: { label: t("matters.undo"), run: () => tickOff(id, false) } }); },
    onError: (error) => toast({ title: error.message, tone: "danger" }),
  });
  const tick = says ? undefined
    : matter == null ? (artifact == null ? undefined : () => tickOff(artifact, !closed))
    : closed ? () => (line.mark === "done" ? reopen : undismiss).mutate(matter)
    : () => finish(row ?? { id: matter, title });
  const asks = row?.action;
  // Reply starts the draft on its mail; the others are the matter's own page.
  const href = asks === "reply" && row?.action_thread ? `${fullHref(mailSource(row.action_thread))}?draft` : matterHref(matter);
  return (
    <Line
      testid="brief-line" title={title} done={closed} mark={line.mark ?? undefined} items={items} onTick={tick} onOpen={open}
      meta={closed && line.at ? <span data-testid="brief-line-mark">{t(`today.brief.mark.${line.mark}` as StringKey, { when: time(line.at) })}</span> : null}
      hint={!closed && line.mark && line.at ? t(`today.brief.${line.mark}` as StringKey, { when: time(line.at) }) : undefined}
      action={asks ? <TextLink data-testid="line-action" href={href} className={ACTION}>{t(`today.ask.${asks}`)}</TextLink> : null}
    >
      <Markdown text={line.text} sources={sources} size="lead" />
    </Line>
  );
}

/** A step of setup, first in the list. Its button is filled, the one thing here that is. */
function SetupLine({ step }: { step: SetupStep }) {
  const { done, total, canWait } = useSetup();
  const later = useDismissChecklist();
  const router = useRouter();
  const { action } = step;
  const press = action?.href ? () => router.push(action.href ?? "") : action?.run;
  return (
    <Line
      testid="setup-line" title={t(step.title)} lead={<SetupRing done={done} total={total} />} onOpen={action?.loading ? undefined : press}
      items={canWait && step.id !== SORTING ? [{ id: "later", label: t("finish.later"), onSelect: () => later.mutate(false) }] : []}
      hint={t("nav.setup.count", { done, total })}
      action={action ? action.href ? <ButtonLink variant="primary" href={action.href}>{t(action.label)}</ButtonLink> : <Button variant="primary" loading={action.loading ?? false} onClick={action.run}>{t(action.label)}</Button> : null}
    >
      <p role={step.tone === "failed" ? "alert" : undefined} className="break-words text-letter text-ink-primary"><strong className="font-medium">{t(step.title)}.</strong> {step.detail}</p>
      {step.extra}
    </Line>
  );
}

const STOPPED: Partial<Record<DayItem["state"], StringKey>> = { failed: "routine.today.failed", asks: "routine.today.needs", missed: "today.routine.missed", down: "today.routine.down" };

/** A routine that stopped. Its circle says it was seen, which is all there is to finish here. */
function RoutineLine({ item, items, onOpen }: { item: DayItem; items: MenuItem[]; onOpen: () => void }) {
  const seen = useRoutineSeen();
  const wake = useWakeUpAction();
  const { of } = item;
  const see = "wakeup" in of ? () => wake.mutate({ action: "seen", id: of.wakeup.id }) : "routine" in of && item.state !== "down" ? () => seen.mutate(of.routine.id) : undefined;
  const words = t(STOPPED[item.state] ?? "routine.today.needs", { name: item.name });
  return (
    <Line testid="routine-attention" title={words} items={items} onTick={see} onOpen={onOpen} hint={item.reason || undefined} action={<Pressable onClick={onOpen} className={ACTION}>{t("today.ask.open")}</Pressable>}>
      <p className="break-words text-letter text-ink-primary">{words}</p>
    </Line>
  );
}

/** What needs the person, one list with no heading: what's left of setup, the brief's lines and
 *  routines that stopped. To-dos are in Your day. The first few, and the rest in place under "more". */
export function NeedsYou({ needs, artifact, sources, routineItems, onOpenRoutine }: { needs: readonly Need[]; artifact: number | null | undefined; sources: SourceRef[]; routineItems: (item: DayItem) => MenuItem[]; onOpenRoutine: (item: DayItem) => void }) {
  const matters = useMatterList(false).data?.matters ?? [];
  const [open, setOpen] = useState(false);
  const shown = useShown();
  // A line done or dismissed stays while it can be taken back, then leaves.
  const [now, setNow] = useState(() => Date.now());
  const live = needs.filter((need) => need.kind !== "todo" && (need.kind !== "line" || !settled(need.line, now)));
  const pending = live.filter((need) => need.kind === "line" && CLOSED.has(need.line.mark ?? "")).length;
  useEffect(() => {
    if (!pending) return;
    const timer = setTimeout(() => setNow(Date.now()), UNDO_MS);
    return () => clearTimeout(timer);
  }, [pending, now]);
  const { first, rest, beyond } = planOf(live, shown, OPENED);
  const row = (need: Need) =>
    need.kind === "setup" ? <SetupLine key={need.key} step={need.step} />
    : need.kind === "line" ? <BriefRow key={need.key} line={need.line} says={need.says} artifact={artifact} row={matters.find((matter) => matter.id === need.line.matter)} sources={sources} />
    : need.kind === "routine" ? <RoutineLine key={need.key} item={need.item} items={routineItems(need.item)} onOpen={() => onOpenRoutine(need.item)} />
    : null;
  if (!live.length) return null;
  return (
    <section aria-label={t("today.needs")} data-testid="needs-you" className="flex flex-col">
      <ul data-testid="brief-lines">{first.map(row)}</ul>
      <div className="-mx-3">
        <Reveal open={open}>
          <div className="px-3">
            <ul>{rest.map(row)}</ul>
            {beyond.length ? <TextLink href={matterHref()} className="ml-6 inline-flex h-control items-center text-md">{t("today.more.elsewhere", { count: beyond.length, place: t("nav.matters") })}</TextLink> : null}
          </div>
        </Reveal>
      </div>
      {rest.length ? <More open={open} count={rest.length + beyond.length} onToggle={() => setOpen(!open)} className="ml-6" /> : null}
    </section>
  );
}

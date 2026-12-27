"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { ApiRequestError } from "@/ui/client/api";
import type { WakeUp } from "@/ui/client/contracts.generated";
import { useWhen } from "@/ui/client/format";
import { useWakeUpAction } from "@/ui/client/sessions";
import { useRoutineActions } from "@/ui/features/agent/routines/useRoutineActions";
import { Icon, type IconName } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { IconButton } from "@/ui/primitives/IconButton";
import type { MenuItem } from "@/ui/primitives/Menu";
import { Pressable } from "@/ui/primitives/Pressable";
import { useToast } from "@/ui/primitives/Toast";
import { t, type StringKey } from "@/ui/strings";
import { useAssistantIfAny } from "./AssistantProvider";
import { isWaiting } from "./placeWakeUps";
import { Trigger } from "./Trigger";

function useAct() {
  const toast = useToast();
  const { mutate, isPending } = useWakeUpAction();
  return { isPending, act: (action: "cancel" | "undo" | "runNow", id: number) => mutate({ action, id }, { onError: (error) => toast({ title: error instanceof ApiRequestError ? error.detail.message : t("wakeup.failedAction") }) }) };
}

function useStart() {
  const when = useWhen();
  return (wakeup: WakeUp) => (wakeup.due ? when(wakeup.due) : (wakeup.waits_text ?? ""));
}

const ARRIVED = { mail: ["fromEmail", "trigger.mail"], message: ["chat", "trigger.message"], file: ["file", "trigger.file"], you: ["check", "trigger.taskOn"] } as const satisfies Record<string, readonly [IconName, StringKey]>;

/** What set this run going: its time, what it waited for, or its task. `said` is the run's own words. */
function causeOf(wakeup: WakeUp | undefined, ranAt: string | null, said: string): { icon: IconName; cause: string; about: string } {
  if (!wakeup) return { icon: "time", cause: t("trigger.wakeup"), about: said };
  if (wakeup.task != null) {
    if (!said.startsWith(wakeup.purpose)) return { icon: "reply", cause: t("trigger.reply"), about: said };
    return wakeup.starts_task ? { icon: "play", cause: t("trigger.taskStarted"), about: wakeup.task_title || wakeup.title } : { icon: "tasks", cause: t("trigger.taskOn"), about: wakeup.title };
  }
  const { waits_for: waits, due, title } = wakeup;
  // With a time as well, whichever came first set it going.
  if (waits && !(due && ranAt && new Date(ranAt) >= new Date(due))) return { icon: ARRIVED[waits.on][0], cause: t(ARRIVED[waits.on][1]), about: title };
  return { icon: "time", cause: t("trigger.wakeup"), about: title };
}

/** One that ran, over what it did. A click opens what Posty told itself to do. */
function Ran({ wakeup, ranAt, said, now, items = [], side, status }: { wakeup?: WakeUp | undefined; ranAt: string | null; said: string; now?: ReactNode; items?: readonly MenuItem[]; side?: ReactNode; status?: string }) {
  const [open, setOpen] = useState(false);
  const { icon, cause, about } = causeOf(wakeup, ranAt, said);
  const more = wakeup?.task == null && said !== about;
  return (
    <div role="note" data-testid="wakeup-marker" data-status={status} className="flex flex-col items-start gap-2">
      <Trigger mark={<Icon name={icon} className="h-4 w-4 shrink-0" />} cause={cause} time={ranAt} now={now} items={items} {...(more ? { open, onPress: () => setOpen(!open) } : {})}>{about}</Trigger>
      {side}
      {open && more ? <p data-testid="wakeup-open" className="whitespace-pre-wrap break-words px-3 text-md text-ink-secondary">{said}</p> : null}
    </div>
  );
}

/** One still to come: a light line after a small clock, with its title and where it is. A click opens
 *  what Posty told itself to do, with what can be done about it. */
function Line({ title, purpose, now, error, side, action, status, items = [] }: { title: string; purpose: string; now: ReactNode; error?: string | null; side?: ReactNode; action?: ReactNode; status?: string; items?: readonly MenuItem[] }) {
  const [open, setOpen] = useState(false);
  const more = purpose !== title || Boolean(action);
  const row = "flex min-w-0 flex-1 items-center gap-2 rounded-md py-1 pl-1 text-left";
  const line = (
    <>
      <Icon name="time" className="h-4 w-4 shrink-0 text-ink-faint" />
      <span title={title} className={`min-w-0 truncate text-md ${status === "cancelled" ? "text-ink-secondary" : "text-ink-primary"}`}>{title}</span>
      <span data-testid="wakeup-now" className="flex shrink-0 items-center gap-1 text-sm tabular-nums text-ink-muted">{now}</span>
    </>
  );
  return (
    <div role="note" data-testid="wakeup-marker" data-status={status} className="-mt-1 flex flex-col gap-1">
      <ContextMenu items={[...items]}>
        <div className="flex items-center gap-2">
          {more ? <Pressable aria-expanded={open} onClick={() => setOpen(!open)} className={`focus-ring ${row} transition-colors duration-fast hover:bg-hover`}>{line}</Pressable> : <div className={row}>{line}</div>}
          {side}
        </div>
      </ContextMenu>
      {error ? <p className="break-words ml-1 pl-5 text-sm text-ink-muted">{error}</p> : null}
      {open && more ? (
        <div data-testid="wakeup-open" className="flex flex-col items-start gap-2 ml-1 pl-5">
          {purpose !== title ? <p className="whitespace-pre-wrap break-words text-md text-ink-secondary">{purpose}</p> : null}
          {action}
        </div>
      ) : null}
    </div>
  );
}

/** A wake-up in its chat, a line until it runs and then the box over its run: what it's for, when, and what can be done about it. `ranAt` is when its
 *  run started, once it has one here; `asks` is that run waiting for the person's answer or OK.
 *  `onHidden` hears whether a waiting one is out of view. */
export function WakeUpMarker({ wakeup, agent, ranAt, asks, onHidden }: { wakeup: WakeUp; agent: string; ranAt?: string | null; asks: boolean; onHidden: (id: number, hidden: boolean) => void }) {
  const when = useWhen();
  const inApp = useAssistantIfAny() !== null;
  const { items, dialogs } = useRoutineActions();
  const { act, isPending } = useAct();
  const place = useRef<HTMLDivElement>(null);
  const { id, status, title, purpose, due, waits_text: waits } = wakeup;
  const waiting = isWaiting(wakeup);
  useEffect(() => {
    const mark = place.current;
    if (!waiting || !mark || typeof IntersectionObserver === "undefined") return;
    const watch = new IntersectionObserver((seen) => onHidden(id, !seen.at(-1)!.isIntersecting), { root: mark.closest("[role=log]") });
    watch.observe(mark);
    return () => {
      watch.disconnect();
      onHidden(id, false);
    };
  }, [id, waiting, onHidden]);

  const press = (action: "cancel" | "undo" | "runNow", label: string) => (
    <Button variant="secondary" disabled={isPending} aria-label={`${label}: ${title}`} onClick={() => act(action, id)}>{label}</Button>
  );
  const start = due ? when(due) : "";
  const missed = status === "missed" || status === "failed";
  // Once its time has passed there's nothing to go back to.
  const undoable = status === "cancelled" && (!due || new Date(due) > new Date());
  let now: ReactNode;
  if (status === "queued") now = t("wakeup.queued");
  else if (waiting) now = due ? t("wakeup.starts", { when: start }) : t("task.next.until", { what: waits ?? "" });
  else if (missed) now = <span className="font-medium text-status-warning">{t(status === "missed" ? "wakeup.missed" : "wakeup.failed")}{start ? ` · ${start}` : ""}</span>;
  else if (status === "cancelled") now = t("wakeup.cancelled");
  else if (status === "running" && asks) now = <span className="text-agent-waiting">{t("work.asks", { agent })}</span>;
  else if (wakeup.late && ranAt && due) now = t("wakeup.ranLate", { time: when(ranAt, due) });
  const menu = undoable ? [{ id: "undo", label: t("wakeup.undo"), icon: "retry" as const, onSelect: () => act("undo", id) }] : items({ wakeup }).filter((item) => inApp || item.id !== "edit");
  const again = missed ? press("runNow", t("wakeup.runNow")) : null;
  if (ranAt || status === "running" || status === "done") return <div>{dialogs}<Ran wakeup={wakeup} ranAt={ranAt ?? wakeup.ran ?? due} said={purpose} now={now} items={menu} side={again} status={status} /></div>;
  return (
    <div ref={place}>
      {dialogs}
      <Line title={title} purpose={purpose} now={now} status={status} items={menu} error={wakeup.error} side={again} action={waiting ? press("cancel", t("wakeup.cancel")) : undoable ? press("undo", t("wakeup.undo")) : null} />
    </div>
  );
}

/** A run whose wake-up has moved on to a later run, is its task's, or isn't loaded yet. */
export function PastWakeUp({ time, wakeup, said }: { time: string | null; wakeup: WakeUp | undefined; said: string }) {
  return <Ran wakeup={wakeup} ranAt={time} said={said} />;
}

/** Everything this chat waits for, in one line above the box while a marker is out of view. */
export function WaitingWakeUps({ wakeups }: { wakeups: readonly WakeUp[] }) {
  const start = useStart();
  const { act, isPending } = useAct();
  const [open, setOpen] = useState(false);
  return (
    <section aria-label={t("wakeup.list")} data-testid="wakeups-waiting" className="flex flex-col gap-1 rounded-lg bg-surface-card p-2">
      <Pressable aria-expanded={open} onClick={() => setOpen(!open)} className="focus-ring flex items-center gap-2 rounded-sm px-1 text-left text-sm text-ink-muted">
        <Icon name="time" className="h-3 w-3" />
        {t("wakeup.waiting", { count: wakeups.length })}
        <Icon name={open ? "chevronDown" : "chevronRight"} className="ml-auto h-3 w-3" />
      </Pressable>
      {open ? (
        <ol className="grid max-h-popover grid-cols-waiting items-center gap-x-3 overflow-y-auto pl-1">
          {wakeups.map((wakeup) => (
            <li key={wakeup.id} className="contents">
              <span title={start(wakeup)} className="max-w-field truncate text-sm tabular-nums text-ink-muted">{start(wakeup)}</span>
              <span title={wakeup.title} className="truncate text-md text-ink-secondary">{wakeup.title}</span>
              <IconButton icon="close" label={`${t("wakeup.cancel")}: ${wakeup.title}`} disabled={isPending} onClick={() => act("cancel", wakeup.id)} />
            </li>
          ))}
        </ol>
      ) : null}
    </section>
  );
}

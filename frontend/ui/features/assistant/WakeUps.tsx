"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { ApiRequestError } from "@/ui/client/api";
import type { WakeUp } from "@/ui/client/contracts.generated";
import { useWhen } from "@/ui/client/format";
import { useWakeUpAction } from "@/ui/client/sessions";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { IconButton } from "@/ui/primitives/IconButton";
import { Pressable } from "@/ui/primitives/Pressable";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import { isWaiting } from "./placeWakeUps";

function useAct() {
  const toast = useToast();
  const { mutate, isPending } = useWakeUpAction();
  return { isPending, act: (action: "cancel" | "undo" | "runNow", id: number) => mutate({ action, id }, { onError: (error) => toast({ title: error instanceof ApiRequestError ? error.detail.message : t("wakeup.failedAction") }) }) };
}

/** One marker, one place. Filled while there's something to press; plain once it ran. */
function Marker({ when, agent, state, purpose, error, action, status }: { when: string; agent: string; state?: ReactNode; purpose: string; error?: string | null; action?: ReactNode; status?: string }) {
  return (
    <div role="note" data-testid="wakeup-marker" data-status={status} className={`flex items-center gap-3 px-3 ${action ? "rounded-lg bg-surface-sunken py-2 pr-2" : ""}`}>
      <Icon name="time" className="h-4 w-4 shrink-0 text-ink-muted" />
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="text-sm tabular-nums text-ink-muted">{agent} · {when}{state ? <> · {state}</> : null}</span>
        <span className={`break-words text-md ${action ? "text-ink-primary" : "text-ink-secondary"}`}>{purpose}</span>
        {error ? <span className="break-words text-sm text-ink-muted">{error}</span> : null}
      </span>
      {action}
    </div>
  );
}

/** A wake-up in its chat: when, what for, and what can be done about it. `ranAt` is when its run
 *  started, once it has one here. `onHidden` hears whether a waiting one is out of view. */
export function WakeUpMarker({ wakeup, agent, ranAt, onHidden }: { wakeup: WakeUp; agent: string; ranAt?: string | null; onHidden: (id: number, hidden: boolean) => void }) {
  const when = useWhen();
  const { act, isPending } = useAct();
  const place = useRef<HTMLDivElement>(null);
  const { id, status, purpose, due } = wakeup;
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
    <Button variant={action === "runNow" ? "secondary" : "quiet"} disabled={isPending} aria-label={`${label}: ${purpose}`} onClick={() => act(action, id)}>{label}</Button>
  );
  const alert = (text: string) => <span className="font-medium text-status-warning">{text}</span>;
  let state: ReactNode;
  let action: ReactNode;
  if (waiting) {
    if (status === "queued") state = t("wakeup.queued");
    action = press("cancel", t("wakeup.cancel"));
  } else if (status === "missed" || status === "failed") {
    state = alert(t(status === "missed" ? "wakeup.missed" : "wakeup.failed"));
    action = press("runNow", t("wakeup.runNow"));
  } else if (status === "cancelled") {
    state = t("wakeup.cancelled");
    // Once its time has passed there's nothing to go back to.
    if (new Date(due) > new Date()) action = press("undo", t("wakeup.undo"));
  } else if (wakeup.late && ranAt) {
    state = <span className="font-medium text-ink-secondary">{t("wakeup.ranLate", { time: when(ranAt, due) })}</span>;
  }
  return (
    <div ref={place}>
      {/* With a run here, that run's own answer says what went wrong. */}
      <Marker when={when(due)} agent={agent} state={state} purpose={purpose} action={action} status={status} error={ranAt ? null : wakeup.error} />
    </div>
  );
}

/** A run whose wake-up has moved on to a later run, or isn't loaded yet: only its words. */
export function PastWakeUp({ time, agent, purpose }: { time: string | null; agent: string; purpose: string }) {
  const when = useWhen();
  return <Marker when={time ? when(time) : ""} agent={agent} purpose={purpose} />;
}

/** Everything this chat waits for, in one line above the box while a marker is out of view. */
export function WaitingWakeUps({ wakeups }: { wakeups: readonly WakeUp[] }) {
  const when = useWhen();
  const { act, isPending } = useAct();
  const [open, setOpen] = useState(false);
  return (
    <section aria-label={t("wakeup.list")} data-testid="wakeups-waiting" className="flex flex-col gap-1 rounded-lg bg-surface-sunken p-2">
      <Pressable aria-expanded={open} onClick={() => setOpen(!open)} className="focus-ring flex items-center gap-2 rounded-sm px-1 text-left text-sm text-ink-muted">
        <Icon name="time" className="h-3 w-3" />
        {t("wakeup.waiting", { count: wakeups.length })}
        <Icon name={open ? "chevronDown" : "chevronRight"} className="ml-auto h-3 w-3" />
      </Pressable>
      {open ? (
        <ol className="grid max-h-popover grid-cols-waiting items-center gap-x-3 overflow-y-auto pl-1">
          {wakeups.map((wakeup) => (
            <li key={wakeup.id} className="contents">
              <span className="text-sm tabular-nums text-ink-muted">{when(wakeup.due)}</span>
              <span title={wakeup.purpose} className="truncate text-md text-ink-secondary">{wakeup.purpose}</span>
              <IconButton icon="close" label={`${t("wakeup.cancel")}: ${wakeup.purpose}`} disabled={isPending} onClick={() => act("cancel", wakeup.id)} />
            </li>
          ))}
        </ol>
      ) : null}
    </section>
  );
}

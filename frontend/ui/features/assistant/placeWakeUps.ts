import type { UIMessage } from "ai";
import type { WakeUp } from "@/ui/client/contracts.generated";
import { factsOf } from "./parts";

export const isWaiting = (wakeup: WakeUp) => wakeup.status === "waiting" || wakeup.status === "queued";

/** Where each wake-up's one marker goes. Once it ran, in place of its run's words (its latest run,
 *  after a Run now). Until then, after the answer it was set in, or the one that replaced it;
 *  at the end while that answer isn't here yet. */
export function placeWakeUps(wakeups: readonly WakeUp[], messages: readonly UIMessage[]) {
  const ran = new Map<number, number>();
  messages.forEach((message, index) => {
    const id = message.role === "user" ? factsOf(message).wakeup : undefined;
    if (id) ran.set(id, index);
  });
  const at = new Map<number, WakeUp>();
  const after = new Map<number, WakeUp[]>();
  const end: WakeUp[] = [];
  for (const wakeup of wakeups) {
    const run = ran.get(wakeup.id);
    if (run !== undefined) {
      at.set(run, wakeup);
      continue;
    }
    // Its run shows itself in a moment.
    if (wakeup.status === "running" || wakeup.status === "done") continue;
    const set = wakeup.set_in_turn;
    const index = set === null ? -1 : messages.findIndex((message) => message.role === "assistant" && (factsOf(message).turn ?? -1) >= set);
    if (index < 0) end.push(wakeup);
    else after.set(index, [...(after.get(index) ?? []), wakeup]);
  }
  return { at, after, end };
}

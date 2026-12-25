"use client";

import { useRouter } from "next/navigation";
import { useWakeUpAction } from "@/ui/client/sessions";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import type { DayItem } from "./dayView";
import { pageOf } from "./useRoutineActions";

/** Opens one from a list: a wake-up is its chat; a routine is its own page, or the chat it's running in. */
export function useOpenItem(onOpenPrep: (id: number) => void) {
  const assistant = useAssistant();
  const router = useRouter();
  const wake = useWakeUpAction();
  return (item: DayItem) => {
    if ("wakeup" in item.of) {
      assistant.openSession(item.of.wakeup.session);
      if (item.state === "failed") wake.mutate({ action: "seen", id: item.of.wakeup.id });
    } else if (item.state === "running" && item.session) assistant.openSession(item.session);
    else if ("prep" in item.of) onOpenPrep(item.of.prep.id as number);
    else router.push(pageOf(item.of) as string);
  };
}

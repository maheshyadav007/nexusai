"use client";

import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { Button } from "@/ui/primitives/Button";
import { t } from "@/ui/strings";

/** Puts this in the box of the open chat, to ask about. With words of its own it's asked at once, in a new one. */
export function AskAgent({ context, title, label, text }: { context: string[]; title?: string; label?: string; text?: string; quiet?: boolean }) {
  const assistant = useAssistant();
  return (
    <Button variant="ai" thinking loading={assistant.starting} onClick={() => (context.length && !text ? assistant.add(context.map((ref) => ({ ref, label: title ?? "" }))) : assistant.start({ context, ...(title ? { title } : {}), ...(text ? { text } : {}) }))}>
      {label ?? t("agent.ask")}
    </Button>
  );
}

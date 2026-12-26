"use client";

import Link from "next/link";
import type { PreparedMessage } from "@/ui/client/contracts.generated";
import { usePrepared } from "@/ui/client/work";
import { t } from "@/ui/strings";
import { taskHref } from "./useTaskMenu";

/** Messages waiting for a Send, a line for each task or chat they're from, where they're read. */
export function ReadyToSend() {
  const messages = usePrepared().data?.messages ?? [];
  if (!messages.length) return null;
  const homes = new Map<string, PreparedMessage[]>();
  for (const one of messages) {
    const href = one.message.task ? taskHref(one.message.task) : `/agent/sessions/${one.session}?view=full`;
    homes.set(href, [...(homes.get(href) ?? []), one]);
  }
  return (
    <ul aria-label={t("task.queue.title")} data-testid="ready-to-send" className="flex flex-col">
      {[...homes].map(([href, list]) => (
        <li key={href}>
          <Link href={href} className="focus-ring flex min-h-control items-center justify-between gap-3 rounded-sm text-md text-ink-primary transition-colors duration-fast hover:bg-hover">
            <span className="truncate">{list[0]!.title || t("task.message.to", { to: [...new Set(list.map((one) => one.message.to_name))].join(", ") })}</span>
            <span className="shrink-0 font-medium text-status-danger">{t("todo.ready", { count: list.length })}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

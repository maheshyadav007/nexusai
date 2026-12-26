"use client";

import { useState } from "react";
import { useEditQueued, useRemoveQueued, useSendQueueNow, useSessionQueue } from "@/ui/client/sessions";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input } from "@/ui/primitives/Input";
import { t } from "@/ui/strings";

/** What the person typed while the agent worked, waiting above the box in the order it was typed.
 *  Each can be changed or taken back; Send now stops the agent and sends them at once. */
export function QueuedMessages({ session, agent }: { session: string; agent: string }) {
  const queue = useSessionQueue(session);
  const edit = useEditQueued();
  const remove = useRemoveQueued();
  const sendNow = useSendQueueNow();
  const [editing, setEditing] = useState<{ id: number; text: string } | null>(null);
  const items = queue.data?.items ?? [];
  if (!items.length) return null;
  const save = () => {
    if (editing && editing.text.trim()) edit.mutate({ id: editing.id, text: editing.text.trim() });
    setEditing(null);
  };
  return (
    <section aria-label={t("chat.queue.label")} data-testid="chat-queue" className="flex flex-col gap-1 rounded-lg bg-surface-card p-2">
      <header className="flex items-center justify-between gap-3 px-1">
        <span className="text-sm text-ink-muted">{t("chat.queue.hint", { agent })}</span>
        <Button variant="quiet" size="inline" disabled={sendNow.isPending} onClick={() => sendNow.mutate(session)}>{t("chat.queue.sendNow")}</Button>
      </header>
      <ol className="flex flex-col">
        {items.map((item) => (
          <li key={item.id} data-testid="chat-queued" className="group flex items-center gap-2 rounded-md px-1 hover:bg-hover">
            {editing?.id === item.id ? (
              <Input
                aria-label={t("chat.queue.edit")}
                // eslint-disable-next-line jsx-a11y/no-autofocus -- the person just chose to edit it
                autoFocus
                value={editing.text}
                onChange={(event) => setEditing({ id: item.id, text: event.target.value })}
                onBlur={save}
                onKeyDown={(event) => {
                  if (event.key === "Enter") save();
                  // Handled here: Esc cancels the edit and must not also put the chat away.
                  if (event.key === "Escape") {
                    event.preventDefault();
                    setEditing(null);
                  }
                }}
              />
            ) : (
              <span className="min-w-0 flex-1 truncate py-1 text-md text-ink-secondary">{item.text}</span>
            )}
            {item.attached?.length ? <span title={item.attached.map((one) => one.label).join("\n")} className="flex shrink-0 items-center gap-1 text-sm tabular-nums text-ink-muted"><Icon name="attachment" className="h-3 w-3" /><span aria-hidden>{item.attached.length}</span><span className="sr-only">{t("chat.attach.count", { count: item.attached.length })}</span></span> : null}
            <IconButton icon="edit" label={t("chat.queue.edit")} onClick={() => setEditing({ id: item.id, text: item.text })} />
            <IconButton icon="close" label={t("chat.queue.remove")} onClick={() => remove.mutate(item.id)} />
          </li>
        ))}
      </ol>
    </section>
  );
}

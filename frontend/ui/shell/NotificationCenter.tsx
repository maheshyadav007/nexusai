"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useDateTime } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { threadOfLink, useClearNotifications, useMarkRead, useMuteNotifications, useNotifications, useRestoreNotifications } from "@/ui/client/notifications";
import { Icon } from "@/ui/icons";
import { useSettings, useUpdateSettings } from "@/ui/client/settings";
import { IconButton } from "@/ui/primitives/IconButton";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { useToast } from "@/ui/primitives/Toast";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { t, tn, type StringKey } from "@/ui/strings";

type Item = NonNullable<ReturnType<typeof useNotifications>["data"]>["items"][number];

// Plain names for the kinds that need the person; anything else reads as Other.
const KIND_NAMES: Readonly<Record<string, StringKey>> = {
  "urgent-mail": "notifications.kind.urgentMail",
  ask: "notifications.kind.ask",
  messages: "notifications.kind.messages",
  reminder: "notifications.kind.reminder",
  overdue: "notifications.kind.overdue",
  "follow-up": "notifications.kind.followUp",
};

/** What needs the person, grouped by kind (newest group first), then everything else as Earlier. */
export function groupNotifications(items: readonly Item[]): { key: string; title: StringKey; items: Item[] }[] {
  const groups = new Map<string, Item[]>();
  const earlier: Item[] = [];
  for (const item of items) {
    if (!item.needs_you) earlier.push(item);
    else {
      const key = item.kind in KIND_NAMES ? item.kind : "other";
      groups.set(key, [...(groups.get(key) ?? []), item]);
    }
  }
  const shown = [...groups].map(([key, list]) => ({ key, title: KIND_NAMES[key] ?? ("notifications.kind.other" as StringKey), items: list }));
  return earlier.length ? [...shown, { key: "earlier", title: "notifications.earlier", items: earlier }] : shown;
}

export function NotificationCenter() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const lead = useLeadName();
  const list = useNotifications(null);
  const markRead = useMarkRead();
  const clear = useClearNotifications();
  const restore = useRestoreNotifications();
  const mute = useMuteNotifications();
  const toast = useToast();
  const format = useDateTime();
  const settings = useSettings();
  const update = useUpdateSettings();
  const muted = settings.data?.sound_muted ?? false;
  const unread = list.data?.unread ?? 0;
  const needs = list.data?.needs_you ?? 0;
  const items = list.data?.items ?? [];
  const label = needs ? t("notifications.needs", { count: needs }) : t("notifications.title");
  return (
    <Popover
      open={open}
      onOpenChange={setOpen}
      label={t("notifications.title")}
      trigger={
        <Pressable aria-label={label} className="relative inline-flex items-center rounded-md p-2 text-ink-secondary transition-colors duration-fast hover:bg-hover hover:text-ink-primary">
          <Icon name="notifications" />
          {/* The dot is only for what needs the person; news waits in the list (NT-2). */}
          {needs ? <span aria-hidden data-testid="notifications-dot" className="absolute right-2 top-2 h-1 w-1 rounded-full bg-status-danger" /> : null}
        </Pressable>
      }
    >
      <div className="flex flex-col gap-3">
        <div data-testid="notifications-header" className="flex items-center gap-1 whitespace-nowrap">
          <h2 className="text-md font-medium">{t("notifications.title")}</h2>
          {needs ? <span className="text-sm text-ink-muted">{t("notifications.needsShort", { count: needs })}</span> : null}
          <span className="flex-1" />
          <IconButton icon={muted ? "soundOff" : "soundOn"} label={t(muted ? "sound.unmute" : "sound.mute")} aria-pressed={muted} onClick={() => update.mutate({ sound_muted: !muted })} />
          {unread ? <IconButton icon="check" label={t("notifications.markAll")} onClick={() => markRead.mutate(null)} /> : null}
          {items.length ? (
            <IconButton icon="trash" label={t("notifications.clearAll")} onClick={() => clear.mutate(null, {
              // The panel would sit over the toast and its Undo, so it closes; it's empty anyway.
              onSuccess: ({ ids }) => {
                setOpen(false);
                toast({ title: tn("notifications.cleared", ids.length), action: { label: t("matters.undo"), run: () => restore.mutate(ids) } });
              },
              onError: (error) => toast({ title: error.message, tone: "danger" }),
            })} />
          ) : null}
        </div>
        {list.isPending ? <Skeleton /> : null}
        {list.isError ? <ErrorState title={t("notifications.error")} onRetry={() => void list.refetch()} /> : null}
        {list.isSuccess && items.length === 0 ? <EmptyState icon="notifications" title={t("notifications.empty.title")} description={t("notifications.empty.description")} /> : null}
        <div className="flex max-h-popover flex-col gap-3 overflow-y-auto">
          {groupNotifications(items).map((group) => (
            <section key={group.key} aria-label={t(group.title, { agent: lead })} data-testid="notification-group" className="flex flex-col gap-1">
              <h3 className="flex justify-between px-2 text-sm text-ink-muted"><span>{t(group.title, { agent: lead })}</span>{group.key === "earlier" ? null : <span className="tabular-nums">{group.items.length}</span>}</h3>
              <ul className="flex flex-col gap-1">
                {group.items.map((item) => (
                  <li key={item.id} className="group flex items-start gap-1 rounded-sm transition-colors duration-fast hover:bg-hover">
                    <Pressable className="flex min-w-0 flex-1 items-start gap-2 rounded-sm p-2 text-left"
                      onClick={() => {
                        if (!item.read) markRead.mutate(item.id);
                        if (item.link) router.push(item.link);
                      }}
                    >
                      <span className="pt-1">{item.read ? <StatusDot tone="idle" /> : <StatusDot tone="running" />}</span>
                      <span className="min-w-0 flex-1">
                        <span className={`block text-md ${item.needs_you ? "text-ink-primary" : "text-ink-secondary"}`}>{item.title}</span>
                        {item.detail ? <span className="block text-sm text-ink-muted">{item.detail}</span> : null}
                        <span className="block text-sm tabular-nums text-ink-muted">{format(item.time)}</span>
                      </span>
                    </Pressable>
                    {item.read && !item.about && !threadOfLink(item.link) ? null : (
                      <span className="flex opacity-0 transition-opacity duration-fast focus-within:opacity-100 group-hover:opacity-100">
                        {item.read ? null : <IconButton icon="check" label={t("notifications.markRead")} onClick={() => markRead.mutate(item.id)} />}
                        {item.about || threadOfLink(item.link) ? (
                          <IconButton icon="notificationsOff" label={item.about ? t("notifications.mute", { who: item.about }) : t("notifications.muteSender")} onClick={() => mute.mutate({ about: item.about ?? "", thread: threadOfLink(item.link), muted: true }, {
                            onSuccess: (who) => {
                              if (!item.read) markRead.mutate(item.id);
                              toast({ title: t("notifications.muted", { who }), action: { label: t("matters.undo"), run: () => mute.mutate({ about: who, muted: false }) } });
                            },
                            onError: (error) => toast({ title: error.message, tone: "danger" }),
                          })} />
                        ) : null}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      </div>
    </Popover>
  );
}

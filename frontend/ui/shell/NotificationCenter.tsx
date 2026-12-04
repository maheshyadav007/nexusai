"use client";

import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import { useDateTime } from "@/ui/client/format";
import { useClearNotifications, useMarkRead, useNotifications, useRestoreNotifications } from "@/ui/client/notifications";
import { Icon } from "@/ui/icons";
import { useSettings, useUpdateSettings } from "@/ui/client/settings";
import { Button } from "@/ui/primitives/Button";
import { IconButton } from "@/ui/primitives/IconButton";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { Select } from "@/ui/primitives/Select";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { useToast } from "@/ui/primitives/Toast";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { t, tn } from "@/ui/strings";

const ALL = "all";

/** `extra`: news a page adds at the top, such as what came in since you last looked; `news` puts the
 *  dot on the bell for it. */
export function NotificationCenter({ extra, news = false }: { extra?: ReactNode; news?: boolean } = {}) {
  const router = useRouter();
  const [kind, setKind] = useState(ALL);
  const list = useNotifications(kind === ALL ? null : kind);
  const markRead = useMarkRead();
  const clear = useClearNotifications();
  const restore = useRestoreNotifications();
  const toast = useToast();
  const format = useDateTime();
  const settings = useSettings();
  const update = useUpdateSettings();
  const muted = settings.data?.sound_muted ?? false;
  const unread = list.data?.unread ?? 0;
  const items = list.data?.items ?? [];
  const label = unread ? t("notifications.unread", { count: unread }) : t("notifications.title");
  return (
    <Popover
      label={t("notifications.title")}
      trigger={
        <Pressable aria-label={label} className="relative inline-flex items-center rounded-md p-2 text-ink-secondary transition-colors duration-fast hover:bg-hover hover:text-ink-primary">
          <Icon name="notifications" />
          {/* Something new is a dot on the bell; the number is inside (2026-12 look). */}
          {unread || news ? <span aria-hidden data-testid="notifications-dot" className="absolute right-2 top-2 h-1 w-1 rounded-full bg-status-danger" /> : null}
        </Pressable>
      }
    >
      <div className="flex flex-col gap-3">
        {extra}
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-md font-medium">{t("notifications.title")}</h2>
          <span className="flex-1" />
          <IconButton icon={muted ? "soundOff" : "soundOn"} label={t(muted ? "sound.unmute" : "sound.mute")} aria-pressed={muted} onClick={() => update.mutate({ sound_muted: !muted })} />
          {unread ? (
            <Button variant="quiet" onClick={() => markRead.mutate(null)}>
              {t("notifications.markAll")}
            </Button>
          ) : null}
          {items.length ? (
            <Button variant="quiet" onClick={() => clear.mutate(kind === ALL ? null : kind, {
              onSuccess: ({ ids }) => {
                setKind(ALL);
                toast({ title: tn("notifications.cleared", ids.length), action: { label: t("matters.undo"), run: () => restore.mutate(ids) } });
              },
              onError: (error) => toast({ title: error.message, tone: "danger" }),
            })}>
              {t("notifications.clearAll")}
            </Button>
          ) : null}
        </div>
        {(list.data?.kinds.length ?? 0) > 1 ? (
          <Select label={t("notifications.filter")} value={kind} options={[{ value: ALL, label: t("notifications.all") }, ...(list.data?.kinds ?? []).map((value) => ({ value, label: value }))]} onChange={setKind} />
        ) : null}
        {list.isPending ? <Skeleton /> : null}
        {list.isError ? <ErrorState title={t("notifications.error")} onRetry={() => void list.refetch()} /> : null}
        {list.isSuccess && items.length === 0 ? <EmptyState icon="notifications" title={t("notifications.empty.title")} description={t("notifications.empty.description")} /> : null}
        <ul className="flex max-h-popover flex-col gap-1 overflow-y-auto">
          {items.map((item) => (
            <li key={item.id}>
              <Pressable className="flex w-full items-start gap-2 rounded-sm p-2 text-left transition-colors duration-fast hover:bg-hover"
                onClick={() => {
                  if (!item.read) markRead.mutate(item.id);
                  if (item.link) router.push(item.link);
                }}
              >
                <span className="pt-1">{item.read ? <StatusDot tone="idle" /> : <StatusDot tone="running" />}</span>
                <span className="min-w-0 flex-1">
                  <span className="block text-md text-ink-primary">{item.title}</span>
                  {item.detail ? <span className="block text-sm text-ink-muted">{item.detail}</span> : null}
                  <span className="block text-sm tabular-nums text-ink-muted">{format(item.time)}</span>
                </span>
              </Pressable>
            </li>
          ))}
        </ul>
      </div>
    </Popover>
  );
}

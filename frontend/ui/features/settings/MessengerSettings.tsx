"use client";

import type { Messenger } from "@/ui/client/contracts.generated";
import { useLeadName } from "@/ui/client/home";
import { useMessenger, useRetrySend, useSetMessenger, useSetRoom } from "@/ui/client/messages";
import { Button } from "@/ui/primitives/Button";
import { ChipInput } from "@/ui/primitives/ChipInput";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Popover } from "@/ui/primitives/Popover";
import { replyOptions } from "@/ui/client/messages";
import { Segmented } from "@/ui/primitives/Segmented";
import { ExpandRow } from "@/ui/primitives/ExpandRow";
import { SettingRow } from "@/ui/primitives/SettingRow";
import { Card } from "@/ui/primitives/Card";
import { Pressable } from "@/ui/primitives/Pressable";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { Switch } from "@/ui/primitives/Switch";
import { t } from "@/ui/strings";

/** Settings › Messenger (mockup v3, 2026-12-16): the connected messenger, every room's defaults
 *  for Posty and sending, and a preview of what a room gets. A room's right-click menu
 *  overrides these for that room; the defaults live only on the messenger's source. */
export function MessengerSettings() {
  const page = useMessenger();
  if (page.isPending) return <Skeleton className="h-6 w-full" />;
  if (page.isError) return <ErrorState title={t("messenger.error")} onRetry={() => void page.refetch()} />;
  const found = page.data.messenger;
  if (!found) return <EmptyState icon="chat" title={t("messenger.none")} />;
  return <Sheet messenger={found} />;
}

const WHEN = ["messaged", "tagged", "posty"] as const;

/** When Posty sends into a chat, for chats with no choice of their own: one saved value, shown here
 *  and under Permissions. */
function PostyRules({ messenger }: { messenger: Messenger }) {
  const agent = useLeadName();
  const set = useSetMessenger();
  return WHEN.map((field) => (
    <SettingRow key={field} label={t(`rooms.posty.${field}`, { agent })}>
      <Segmented label={t(`rooms.posty.${field}`, { agent })} hideLabel value={messenger.defaults[field]} options={replyOptions()} onChange={(value) => set.mutate({ source: messenger.source, defaults: { ...messenger.defaults, [field]: value } })} />
    </SettingRow>
  ));
}

/** Sending messages, among what Posty may do: a row like the others that opens to the three. */
export function MessagesPermission({ name }: { name: string }) {
  const agent = useLeadName();
  const messenger = useMessenger().data?.messenger;
  if (!messenger) return null;
  const options = replyOptions();
  const said = WHEN.map((field) => t(`permissions.messages.${field}`, { agent, level: options.find((option) => option.value === messenger.defaults[field])?.label ?? "" })).join(" · ");
  return (
    <ExpandRow variant="plain" testid="permission-section" label={t("permissions.section.open", { name })} title={name} meta={said}>
      <PostyRules messenger={messenger} />
    </ExpandRow>
  );
}

function Sheet({ messenger }: { messenger: Messenger }) {
  const agent = useLeadName();
  const set = useSetMessenger();
  const retry = useRetrySend();
  const save = (change: { posty_tag?: boolean; posty_words?: string[] }) => set.mutate({ source: messenger.source, ...change });
  const broken = messenger.state === "error";
  return (
    <div className="flex flex-col gap-5">
      <p className="flex items-center gap-2 text-md text-ink-secondary">
        <StatusDot tone={broken ? "failed" : messenger.state === "live" ? "ok" : "idle"} />
        <span className={broken ? "text-status-danger" : ""}>{t(broken ? "messenger.state.error" : messenger.state === "live" ? "messenger.state.live" : "messenger.state.starting")}</span>
        <span className="text-ink-muted">{t("messenger.meta", { who: messenger.person_id, rooms: messenger.rooms })}</span>
      </p>

      {messenger.failed.length ? (
        <ul aria-label={t("messenger.failed", { count: messenger.failed.length })} className="flex flex-col gap-1 rounded-lg bg-status-danger/10 p-2">
          {messenger.failed.map((item) => (
            <li key={item.id} className="flex items-center gap-3 rounded-md px-2 py-1 text-md">
              <span className="text-status-danger">{t("messenger.failed", { count: 1 })}{item.unconfirmed ? ` · ${t("messenger.unconfirmed")}` : ""}</span>
              <span className="min-w-0 flex-1 truncate text-ink-secondary">{item.room_name} · {item.text}</span>
              <Button size="inline" loading={retry.isPending} onClick={() => retry.mutate(item.id)}>{t("messenger.retry")}</Button>
            </li>
          ))}
        </ul>
      ) : null}

      <Card title={t("messenger.posty.label", { agent })}>
        <PostyRules messenger={messenger} />
      </Card>
      <Card title={t("messenger.title")} hideTitle>
        <SettingRow label={t("messenger.words", { agent })} wide>
          <span className="w-full rounded-md border border-line-subtle bg-surface-raised">
            <ChipInput label={t("messenger.words", { agent })} values={messenger.posty_words} onChange={(posty_words) => save({ posty_words })} placeholder={t("messenger.words.add")} more={t("messenger.words.add")} />
          </span>
        </SettingRow>
        <SettingRow label={t("messenger.tag", { agent })}>
          <Switch hideLabel label={t("messenger.tag", { agent })} checked={messenger.posty_tag} disabled={set.isPending} onChange={(posty_tag) => save({ posty_tag })} />
        </SettingRow>
        <OwnRooms messenger={messenger} />
      </Card>
    </div>
  );
}

/** The rooms that chose for themselves, each with a way back to the defaults. */
function OwnRooms({ messenger }: { messenger: Messenger }) {
  const setRoom = useSetRoom();
  const count = messenger.custom_rooms.length;
  const row = (
    <span className="flex min-h-control w-full items-center gap-3 border-t border-line-subtle py-3 text-left">
      <span className="min-w-0 flex-1 text-md text-ink-primary">{t("messenger.ownRooms")}</span>
      <span className="text-md tabular-nums text-ink-secondary">{count}</span>
    </span>
  );
  if (!count) return row;
  return (
    <Popover label={t("messenger.ownRooms")} align="start" trigger={<Pressable className="focus-ring rounded-md hover:bg-hover">{row}</Pressable>}>
      <ul className="flex flex-col">
        {messenger.custom_rooms.map((room) => (
          <li key={room.id} className="flex items-center gap-2 rounded-sm px-2 py-1 text-md">
            <span className="min-w-0 flex-1 truncate">{room.name}</span>
            <Button size="inline" variant="quiet" disabled={setRoom.isPending} onClick={() => setRoom.mutate({ id: room.id, reset: ["posty"] })}>{t("messenger.useDefaults")}</Button>
          </li>
        ))}
      </ul>
    </Popover>
  );
}

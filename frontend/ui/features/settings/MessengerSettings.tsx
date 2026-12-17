"use client";

import type { ReactNode } from "react";
import type { Messenger, RoomPostyRules } from "@/ui/client/contracts.generated";
import { useLeadName } from "@/ui/client/home";
import { useMessenger, useRetrySend, useSetMessenger, useSetRoom } from "@/ui/client/messages";
import { usePermissionModes } from "@/ui/client/sessions";
import { Button } from "@/ui/primitives/Button";
import { ChipInput } from "@/ui/primitives/ChipInput";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { Select } from "@/ui/primitives/Select";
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

function Sheet({ messenger }: { messenger: Messenger }) {
  const agent = useLeadName();
  const set = useSetMessenger();
  const retry = useRetrySend();
  const modes = usePermissionModes();
  const options = (modes.data?.modes ?? []).map((mode) => ({ value: mode.id, label: mode.name }));
  const busy = set.isPending;
  const save = (change: { send?: boolean; posty_tag?: boolean; posty_words?: string[]; defaults?: RoomPostyRules }) => set.mutate({ source: messenger.source, ...change });
  const rules = messenger.defaults;
  const rule = (change: Partial<RoomPostyRules>) => save({ defaults: { ...rules, ...change } });
  const broken = messenger.state === "error";
  return (
    <section aria-label={t("messenger.title")} className="flex flex-col gap-6 rounded-lg bg-surface-raised p-7 shadow-raised">
      <header className="group flex flex-wrap items-end gap-x-4 gap-y-1">
        <h2 className="font-serif text-display leading-none text-ink-primary">{t("messenger.title")}</h2>
        <p className="flex items-center gap-2 pb-1 text-md text-ink-secondary">
          <StatusDot tone={broken ? "failed" : messenger.state === "live" ? "ok" : "idle"} />
          <span className={broken ? "text-status-danger" : ""}>{t(broken ? "messenger.state.error" : messenger.state === "live" ? "messenger.state.live" : "messenger.state.starting")}</span>
          <span className="text-ink-muted opacity-0 transition-opacity duration-fast group-hover:opacity-100 group-focus-within:opacity-100">{t("messenger.meta", { who: messenger.person_id, rooms: messenger.rooms })}</span>
        </p>
      </header>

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

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="flex flex-col gap-2">
          <Label>{t("messenger.posty.label", { agent })}</Label>
          <Group>
            <Row label={t("messenger.posty.direct", { agent })}>
              <Select quiet label={t("rooms.posty.directMode")} value={rules.direct_mode} options={options} disabled={busy} onChange={(direct_mode) => rule({ direct_mode })} />
              <Switch hideLabel label={t("messenger.posty.direct", { agent })} checked={!!rules.on_posty} disabled={busy} onChange={(on_posty) => rule({ on_posty })} />
            </Row>
            <Row label={t("messenger.posty.behalf")}>
              <Select quiet label={t("rooms.posty.behalfMode")} value={rules.behalf_mode} options={options} disabled={busy} onChange={(behalf_mode) => rule({ behalf_mode })} />
              <Switch hideLabel label={t("messenger.posty.behalf")} checked={!!rules.on_me} disabled={busy} onChange={(on_me) => rule({ on_me })} />
            </Row>
            <Row label={t("messenger.words", { agent })}>
              <span className="w-1/2 rounded-md border border-line-subtle bg-surface-page">
                <ChipInput label={t("messenger.words", { agent })} values={messenger.posty_words} onChange={(posty_words) => save({ posty_words })} placeholder={t("messenger.words.add")} more={t("messenger.words.add")} />
              </span>
            </Row>
          </Group>
          <Label>{t("messenger.sending")}</Label>
          <Group>
            <Row label={t("messenger.send", { agent })}>
              <Switch hideLabel label={t("messenger.send", { agent })} checked={messenger.send} disabled={busy} onChange={(send) => save({ send })} />
            </Row>
            <Row label={t("messenger.tag", { agent })}>
              <Switch hideLabel label={t("messenger.tag", { agent })} checked={messenger.posty_tag} disabled={busy} onChange={(posty_tag) => save({ posty_tag })} />
            </Row>
          </Group>
          <Label>{t("messenger.rooms")}</Label>
          <Group>
            <OwnRooms messenger={messenger} />
          </Group>
        </div>
        <Preview send={messenger.send} tag={messenger.posty_tag} agent={agent} />
      </div>
    </section>
  );
}

function Label({ children }: { children: ReactNode }) {
  return <p className="mt-2 px-2 text-sm text-ink-muted first:mt-0">{children}</p>;
}

function Group({ children }: { children: ReactNode }) {
  return <div className="flex flex-col divide-y divide-line-subtle rounded-lg bg-surface-sunken px-1">{children}</div>;
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex min-h-control items-center gap-3 px-3 py-3">
      <span className="min-w-0 flex-1 text-md text-ink-primary">{label}</span>
      {children}
    </div>
  );
}

/** The rooms that chose for themselves, each with a way back to the defaults. */
function OwnRooms({ messenger }: { messenger: Messenger }) {
  const setRoom = useSetRoom();
  const count = messenger.custom_rooms.length;
  const row = (
    <span className="flex min-h-control w-full items-center gap-3 px-3 py-3 text-left">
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
            <Button size="inline" variant="quiet" disabled={setRoom.isPending} onClick={() => setRoom.mutate({ id: room.id, reset: ["posty", "reply_where"] })}>{t("messenger.useDefaults")}</Button>
          </li>
        ))}
      </ul>
    </Popover>
  );
}

/** What a room sees, as the switches stand. */
function Preview({ send, tag, agent }: { send: boolean; tag: boolean; agent: string }) {
  return (
    <figure aria-label={t("messenger.preview")} className="flex flex-col gap-2 rounded-lg bg-surface-sunken p-1">
      <figcaption className="flex items-center gap-2 px-3 pt-2 text-sm text-ink-muted">
        <span className="text-md text-ink-primary">{t("messenger.preview.room")}</span>
        <span className="flex-1">{t("messenger.preview.as")}</span>
      </figcaption>
      <div className="flex flex-col gap-3 rounded-md bg-surface-raised p-4 text-md">
        <Line who={t("messenger.preview.them")}>{t("messenger.preview.ask")}</Line>
        {send ? (
          <Line who={t("messenger.preview.you")}>
            {tag ? <span className="block text-ink-muted">{t("messenger.preview.via", { agent })}</span> : null}
            {t("messenger.preview.answer")}
          </Line>
        ) : (
          <div className="rounded-md border border-dashed border-line-strong px-3 py-2">
            <span className="block text-sm text-ink-muted">{t("messenger.preview.only", { agent })}</span>
            {t("messenger.preview.answer")}
          </div>
        )}
      </div>
      <p className="px-3 pb-2 text-sm text-ink-muted">{t(send ? "messenger.preview.sent" : "messenger.preview.kept")}</p>
    </figure>
  );
}

function Line({ who, children }: { who: string; children: ReactNode }) {
  return (
    <div>
      <span className="block text-sm text-ink-muted">{who}</span>
      <span className="text-ink-primary">{children}</span>
    </div>
  );
}

"use client";

import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import type { SessionRow } from "@/ui/client/contracts.generated";
import { useShortDate, useTimeOnly } from "@/ui/client/format";
import { isManagedSession, useSession, useSessions, useUnreadAnswers } from "@/ui/client/sessions";
import { useAgentCards } from "@/ui/client/work";
import { groupSessions } from "@/ui/features/sessions/sessionGroups";
import { Icon } from "@/ui/icons";
import { IconButton } from "@/ui/primitives/IconButton";
import { StateMark } from "@/ui/primitives/StateMark";
import { Mascot } from "@/ui/primitives/Mascot";
import { Menu, type MenuItem } from "@/ui/primitives/Menu";
import { NewMark } from "@/ui/primitives/NewMark";
import { Popover } from "@/ui/primitives/Popover";
import { BareInput, Pressable } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";
import { useAssistant } from "./AssistantProvider";
import { NEW_FULL_CHAT, useNewChat, fullChatPath } from "./newChat";
import { useChatMenu } from "./useChatMenu";

// The recent ones show; the rest are one search away, or on the Sessions page.
const RECENT_SHOWN = 10;
const SESSIONS_PAGE = "/agent/sessions";

type RowMenu = (row: SessionRow) => MenuItem[];

function Lead({ row }: { row: SessionRow }) {
  const card = (useAgentCards().data?.cards ?? []).find((item) => item.id === row.agent);
  if (isManagedSession(row) && card) return <Mascot seed={card.mascot.seed} shape={card.mascot.style} name={card.name} size="sm" />;
  return <Icon name={row.pinned ? "roomPin" : "chat"} className="h-3 w-3 text-ink-faint" />;
}

// Gives way to the ⋯ while the row is pointed at, focused or its menu is open.
const UNDER_MORE = "transition-opacity duration-fast group-focus-within:opacity-0 group-hover:opacity-0 group-data-[state=open]:opacity-0";

/** A chat's line in the list, with its ⋯ at the end when there's something to do with it. */
function Line({ row, current, menu, children }: { row: SessionRow; current: boolean; menu: RowMenu; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const items = menu(row);
  const label = t("chatMenu.label", { title: row.title });
  return (
    <li data-state={open ? "open" : "closed"} className={`group relative rounded-md transition-colors duration-fast hover:bg-selected focus-within:bg-selected data-[state=open]:bg-selected ${current ? "bg-surface-sunken" : ""}`}>
      {children}
      {items.length ? (
        <span className="absolute inset-y-0 right-1 flex items-center opacity-0 transition-opacity duration-fast group-focus-within:opacity-100 group-hover:opacity-100 group-data-[state=open]:opacity-100">
          <Menu label={label} items={items} onOpenChange={setOpen} trigger={<IconButton icon="more" label={label} tooltip={false} />} />
        </span>
      ) : null}
    </li>
  );
}

function Row({ row, current, menu, onPick }: { row: SessionRow; current: boolean; menu: RowMenu; onPick: (id: string) => void }) {
  const time = useTimeOnly();
  const day = useShortDate();
  const today = new Date(row.updated).toDateString() === new Date().toDateString();
  return (
    <Line row={row} current={current} menu={menu}>
      <Pressable onClick={() => onPick(row.id)} aria-current={current || undefined} data-testid="conversation-option" className="focus-ring flex w-full items-center gap-3 rounded-md px-3 py-2 text-left text-md">
        <span className="flex w-4 shrink-0 justify-center"><Lead row={row} /></span>
        <span className="min-w-0 flex-1 truncate text-ink-primary">{row.title}</span>
        {row.status === "waiting" ? (
          <span className={`flex shrink-0 items-center gap-2 text-sm text-agent-waiting ${row.own ? UNDER_MORE : ""}`}><StateMark state="asks" />{t("switcher.yourAnswer")}</span>
        ) : row.status === "running" || row.status === "queued" ? (
          <span className={`flex shrink-0 items-center gap-2 text-sm text-agent-running ${row.own ? UNDER_MORE : ""}`}><StateMark state="working" />{t("sessions.status.running")}</span>
        ) : (
          <span className={`shrink-0 text-sm tabular-nums text-ink-muted ${row.own ? UNDER_MORE : ""}`}>{today ? time(row.updated) : day(row.updated)}</span>
        )}
      </Pressable>
    </Line>
  );
}

/** A chat with an answer the person hasn't seen: a little stronger, with the answer's first line. */
function NewRow({ row, preview, current, menu, onPick }: { row: SessionRow; preview: string; current: boolean; menu: RowMenu; onPick: (id: string) => void }) {
  return (
    <Line row={row} current={current} menu={menu}>
      <Pressable onClick={() => onPick(row.id)} aria-current={current || undefined} data-testid="conversation-new" className="focus-ring flex w-full items-start gap-3 rounded-md px-3 py-2 text-left text-md">
        <span className="flex h-5 w-4 shrink-0 items-center justify-center"><Lead row={row} /></span>
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate font-medium text-ink-primary">{row.title}</span>
          {preview ? <span className="truncate text-sm text-ink-secondary">{preview}</span> : null}
        </span>
        <span className={`flex h-5 items-center ${row.own ? UNDER_MORE : ""}`}><NewMark /></span>
      </Pressable>
    </Line>
  );
}

function Group({ title, rows, current, menu, onPick }: { title: string; rows: readonly SessionRow[]; current: string | null; menu: RowMenu; onPick: (id: string) => void }) {
  if (!rows.length) return null;
  return (
    // A group, not a landmark: the Sessions page beneath has sections with these same names.
    <div role="group" aria-label={title} className="flex flex-col">
      <h3 className="px-3 pb-1 pt-3 text-sm font-medium text-ink-muted">{title}</h3>
      <ul className="flex flex-col">{rows.map((row) => <Row key={row.id} row={row} current={row.id === current} menu={menu} onPick={onPick} />)}</ul>
    </div>
  );
}

/** Which conversation the chat shows: grouped, searchable, roomy. The same in the panel and on
 *  the full page; on the full page, picking a chat or a new one stays full (2026-12-02). */
export function ConversationSwitcher({ full = false, session }: { full?: boolean; session?: string | null } = {}) {
  const assistant = useAssistant();
  const viewing = full ? (session ?? null) : assistant.session;
  const startNew = useNewChat(full);
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const sessions = useSessions(search);
  const rows = sessions.data?.sessions ?? [];
  // A room's chat isn't among the chats listed here, so its title comes from the chat itself.
  const opened = useSession(viewing ?? "");
  const current = rows.find((row) => row.id === viewing) ?? opened.data?.session;
  const router = useRouter();
  const { items: menu, dialogs } = useChatMenu({ onDialog: () => { setOpen(false); setSearch(""); }, onDeleted: (id) => { if (full && id === viewing) router.replace(NEW_FULL_CHAT); } });
  // Who the person is talking to: a new chat is the lead's until it's another agent's.
  const agent = viewing && !current ? null : (current?.agent ?? "session");
  const card = (useAgentCards().data?.cards ?? []).find((item) => item.id === agent);
  const unread = useUnreadAnswers().data?.items ?? [];
  // Only the person's own chats are offered here. An agent's chat shows only while it waits on
  // their answer; the rest are folded on the Sessions page, one click away.
  const own = rows.filter((row) => !isManagedSession(row) || row.status === "waiting");
  // New answers come first, so they're left out of the groups below.
  const fresh = unread.flatMap((item) => own.filter((row) => row.id === item.session).map((row) => ({ row, preview: item.preview })));
  const groups = groupSessions(own.filter((row) => !fresh.some((item) => item.row.id === row.id)));
  const recent = [...groups.today, ...groups.earlier];
  const shown = search ? recent : recent.slice(0, RECENT_SHOWN);
  const today = shown.filter((row) => groups.today.includes(row));
  const earlier = shown.filter((row) => groups.earlier.includes(row));
  const pick = (id: string) => {
    if (full) router.push(fullChatPath(id));
    else assistant.openSession(id);
    setOpen(false);
  };
  const trigger = (
    <Pressable data-testid="conversation-switcher" className="focus-ring flex min-w-0 max-w-full items-center gap-2 rounded-md px-2 py-1 text-md text-ink-primary transition-colors duration-fast hover:bg-hover">
      {current?.status === "waiting" ? <StateMark state="asks" /> : current?.status === "running" ? <StateMark state="working" /> : null}
      {card ? <Mascot seed={card.mascot.seed} shape={card.mascot.style} name={card.name} size="sm" /> : null}
      <span className="sr-only">{t("chat.switch")}: </span>
      {card ? <span data-testid="chat-agent" className="shrink-0 font-medium">{card.name}</span> : null}
      {current ? <span data-testid="chat-title" className="min-w-0 truncate text-ink-muted">{current.title}</span> : <span className="sr-only">{t("chat.new")}</span>}
      <Icon name="chevronDown" className="h-3 w-3 shrink-0 text-ink-muted" />
    </Pressable>
  );
  return (
    <>
      <Popover label={t("chat.switch")} trigger={trigger} align="start" size="menu" open={open} onOpenChange={(next) => { setOpen(next); if (!next) setSearch(""); }}>
        <div className="flex max-h-dialog flex-col">
          <label className="m-2 flex items-center gap-2 rounded-md border border-line-subtle px-3 py-2 text-ink-muted focus-within:border-line-strong">
            <Icon name="search" className="h-3 w-3 shrink-0" />
            <BareInput aria-label={t("switcher.find")} placeholder={t("switcher.find")} value={search} onChange={(event) => setSearch(event.target.value)} className="min-w-0 flex-1 text-md outline-none" />
          </label>
          <div className="min-h-0 flex-1 overflow-y-auto px-1 pb-2">
            {fresh.length ? (
              <div role="group" aria-label={t("switcher.newAnswers", { count: fresh.length })} className="flex flex-col">
                <h3 className="px-3 pb-1 pt-3 text-sm font-medium text-ink-muted">{t("switcher.newAnswers", { count: fresh.length })}</h3>
                <ul className="flex flex-col">{fresh.map((item) => <NewRow key={item.row.id} row={item.row} preview={item.preview} current={item.row.id === viewing} menu={menu} onPick={pick} />)}</ul>
              </div>
            ) : null}
            <Group title={t("sessions.waitingOnYou")} rows={groups.waiting} current={viewing} menu={menu} onPick={pick} />
            <Group title={t("switcher.pinned")} rows={groups.pinned} current={viewing} menu={menu} onPick={pick} />
            <Group title={t("switcher.today")} rows={today} current={viewing} menu={menu} onPick={pick} />
            <Group title={t("switcher.earlier")} rows={earlier} current={viewing} menu={menu} onPick={pick} />
            {!own.length && sessions.isSuccess ? <p className="px-3 py-3 text-md text-ink-muted">{t("switcher.none")}</p> : null}
            <Pressable data-testid="all-sessions" onClick={() => { router.push(SESSIONS_PAGE); setOpen(false); }} className="focus-ring mt-1 flex w-full items-center justify-center gap-1 rounded-md px-3 py-2 text-sm text-ink-muted transition-colors duration-fast hover:bg-hover hover:text-ink-primary">
              {t("switcher.allSessions")}<Icon name="chevronRight" className="h-3 w-3" />
            </Pressable>
          </div>
          <div className="border-t border-line-subtle p-1">
            <Pressable onClick={() => { startNew(); setOpen(false); }} className="focus-ring flex w-full items-center gap-3 rounded-md px-3 py-2 text-md font-medium text-accent-default transition-colors duration-fast hover:bg-hover">
              <Icon name="newChat" className="h-4 w-4" />{t("chat.new")}
            </Pressable>
          </div>
        </div>
      </Popover>
      {dialogs}
    </>
  );
}

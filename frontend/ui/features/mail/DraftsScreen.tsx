"use client";

import { useState } from "react";
import type { Draft } from "@/ui/client/contracts.generated";
import { useShortDate } from "@/ui/client/format";
import { useDrafts, useMailAccounts } from "@/ui/client/mail";
import { Badge } from "@/ui/primitives/Badge";
import { Dialog } from "@/ui/primitives/Dialog";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { HeaderSearch, PageBar, PageBody } from "@/ui/primitives/Page";
import { Pressable } from "@/ui/primitives/Pressable";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t } from "@/ui/strings";
import { Composer, splitQuote } from "./Composer";
import { NewMessage } from "./MailWorkspace";
import { NoAccount, SyncNotice, SyncProblem } from "./MailList";

/** Who it's to, by name where there is one. */
const toWhom = (draft: Draft) => (draft.to ?? []).map((person) => person.name || person.address).join(", ");

/** One line for each conversation, its newest draft first. The list comes newest first. */
export function byConversation(drafts: readonly Draft[]): Draft[][] {
  const groups = new Map<string, Draft[]>();
  for (const draft of drafts) {
    const key = draft.thread_id == null ? `draft-${draft.id}` : `thread-${draft.thread_id}`;
    groups.set(key, [...(groups.get(key) ?? []), draft]);
  }
  return [...groups.values()];
}

function DraftRow({ draft, older = 0, open = false, onOlder, onOpen }: { draft: Draft; older?: number; open?: boolean; onOlder?: () => void; onOpen: () => void }) {
  const when = useShortDate();
  const first = splitQuote(draft.body ?? "")[0].trim().replace(/\s+/g, " ");
  return (
    <li data-testid="draft-row" className="mx-2 flex items-center gap-4 rounded-md px-2 transition-colors duration-fast hover:bg-hover">
      <Pressable onClick={onOpen} className="flex min-w-0 flex-1 items-baseline gap-4 rounded-sm py-3 text-left">
        <span className={`w-folder-list shrink-0 truncate text-md ${toWhom(draft) ? "text-ink-primary" : "text-ink-muted"}`}>{toWhom(draft) || t("mail.draft.noOne")}</span>
        <span className="min-w-0 flex-1 truncate text-md text-ink-muted">
          <span className={draft.subject ? "text-ink-primary" : ""}>{draft.subject || t("mail.noSubject")}</span>
          {first ? <span className="ml-3">{first}</span> : null}
        </span>
      </Pressable>
      {older ? <Pressable aria-expanded={open} aria-label={t("mail.draft.older", { count: older })} onClick={onOlder} className="shrink-0 rounded-sm px-2 text-sm tabular-nums text-ink-muted hover:text-ink-primary">{older + 1}</Pressable> : null}
      {draft.source === "agent" ? <Badge tone="accent">{t("mail.draft.agent")}</Badge> : null}
      <span className="w-guide shrink-0 text-right text-sm tabular-nums text-ink-muted">{draft.updated ? when(draft.updated) : ""}</span>
    </li>
  );
}

export function DraftsScreen() {
  const accounts = useMailAccounts();
  const drafts = useDrafts();
  const [editing, setEditing] = useState<Draft | null>(null);
  const [words, setWords] = useState("");
  // The conversation whose older drafts are shown under its newest.
  const [opened, setOpened] = useState<number | null>(null);
  const wanted = words.trim().toLocaleLowerCase();
  const items = (drafts.data?.drafts ?? []).filter((draft) => !wanted || `${toWhom(draft)} ${draft.subject} ${draft.body}`.toLocaleLowerCase().includes(wanted));
  return (
    <section data-page aria-label={t("nav.drafts")} className="page-frame">
      <PageBar title={t("nav.drafts")} end={<><SyncNotice /><HeaderSearch label={t("mail.drafts.find")} value={words} onChange={setWords} /><NewMessage /></>} />
      <PageBody>
      <SyncProblem />
      {accounts.data && !accounts.data.active ? <NoAccount /> : null}
      {drafts.isPending ? <div className="p-4"><Skeleton className="h-6 w-full" /></div> : null}
      {drafts.isError ? <div className="p-4"><ErrorState title={t("mail.list.error")} onRetry={() => void drafts.refetch()} /></div> : null}
      {drafts.isSuccess && items.length === 0 && accounts.data?.active ? <EmptyState icon="drafts" title={t(wanted ? "mail.drafts.none" : "mail.empty.drafts")} /> : null}
      <ul>
        {byConversation(items).flatMap(([newest, ...older]) => {
          if (!newest) return [];
          const open = older.length > 0 && opened === newest.thread_id;
          return [
            <DraftRow key={newest.id} draft={newest} older={older.length} open={open} onOlder={() => setOpened(open ? null : (newest.thread_id ?? null))} onOpen={() => setEditing(newest)} />,
            ...(open ? older.map((draft) => <DraftRow key={draft.id} draft={draft} onOpen={() => setEditing(draft)} />) : []),
          ];
        })}
      </ul>
      </PageBody>
      <Dialog title={t("mail.compose")} shape="drawer" open={Boolean(editing)} onOpenChange={(open) => (open ? null : setEditing(null))}>
        {editing ? <Composer initial={editing} onDone={() => setEditing(null)} /> : null}
      </Dialog>
    </section>
  );
}

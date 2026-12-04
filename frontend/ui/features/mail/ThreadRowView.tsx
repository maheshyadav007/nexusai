"use client";

import { useLeadName } from "@/ui/client/home";
import Link from "next/link";
import type { ThreadRow } from "@/ui/client/contracts.generated";
import { useShortDate } from "@/ui/client/format";
import { useCategories, useMailAccounts } from "@/ui/client/mail";
import { useThreadActions } from "@/ui/features/mail/threadActions";
import { Highlight } from "@/ui/features/search/SearchFilters";
import { Icon } from "@/ui/icons";
import { AUTOMATED, CALENDAR, keptFromAi } from "@/ui/shell/customMail";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { Tooltip } from "@/ui/primitives/Tooltip";
import { t, type StringKey } from "@/ui/strings";

// A line with nothing to say still takes up its line, so every row is one height.
const BLANK_LINE = "\u00A0";

const STATUS_LABELS: Readonly<Record<string, StringKey>> = {
  waiting_on_you: "mail.status.waitingOnYou",
  waiting_on_others: "mail.status.waitingOnOthers",
  resolved: "mail.status.resolved",
  fyi: "mail.status.fyi",
};

export function statusLabel(status: string): string | null {
  const key = STATUS_LABELS[status];
  return key ? t(key) : null;
}

/** Whether the AI reads it, and why it's where it is, in a word or two: "Hidden: Trading",
 *  "rule: Finance", "AI: Job search", "AI: waiting on you". */
function useWhy(thread: ThreadRow): { hidden: boolean; chip: string | null; full?: string } {
  const categories = useCategories();
  const folder = thread.category ? (categories.data?.categories ?? []).find((item) => item.name === thread.category) : undefined;
  const kept = Boolean(thread.category && (thread.category === AUTOMATED || thread.category === CALENDAR || (folder && keptFromAi(folder))));
  // Kept by its folder, but a person replying named the person, so the AI reads it after all.
  if (kept && thread.named) {
    const [who, ...said] = thread.named.split(": ");
    return { hidden: false, chip: t("mail.why.named"), full: t("mail.why.named.full", { folder: thread.category ?? "", who: who ?? "", quote: said.join(": ") }) };
  }
  const hidden = kept;
  if (hidden) return { hidden, chip: thread.category === AUTOMATED ? t("mail.why.hidden.alone") : t("mail.why.hidden", { folder: thread.category ?? "" }) };
  if (thread.category && thread.category_source === "rule") return { hidden, chip: t("mail.why.rule", { folder: thread.category }) };
  if (thread.category && thread.category_source === "agent") return { hidden, chip: t("mail.why.ai", { what: thread.category }) };
  if (thread.category) return { hidden, chip: thread.category };
  const status = statusLabel(thread.status);
  return { hidden, chip: status && thread.status === "waiting_on_you" ? t("mail.why.ai", { what: status.toLocaleLowerCase() }) : null };
}

function useOtherPeople(thread: ThreadRow): string {
  const accounts = useMailAccounts();
  const me = accounts.data?.accounts.find((account) => account.name === accounts.data?.active)?.profile.auth.user.toLowerCase();
  const others = thread.participants.filter((person) => person !== me);
  const shown = (others.length ? others : thread.participants).slice(0, 3);
  return shown.join(", ");
}

export function ThreadRowView({ thread, excerpt, href, active = false, highlight, reason }: { thread: ThreadRow; excerpt?: string; href?: string; highlight?: string; active?: boolean; reason?: string }) {
  const others = useOtherPeople(thread);
  const lead = useLeadName();
  const people = thread.sender_name || others;
  const format = useShortDate();
  const unread = thread.unread_count > 0;
  const why = useWhy(thread);
  const actions = useThreadActions(thread, href, why.hidden);
  return (
    <ContextMenu items={actions}>
    <Link href={href ?? `/mail/all/${thread.id}`} aria-current={active ? "page" : undefined} className={`focus-ring flex items-start gap-2 border-b border-line-subtle px-3 py-3 transition-colors duration-fast ${active ? "bg-selected" : "hover:bg-hover"}`}>
      <span aria-hidden className={`mt-1 h-2 w-2 shrink-0 rounded-full ${unread ? "bg-accent-default" : ""}`} />
      <span className="flex min-w-0 flex-1 flex-col gap-px">
        <span className="flex items-baseline justify-between gap-3">
          <span className={`min-w-0 truncate text-md ${unread ? "font-medium text-ink-primary" : "text-ink-secondary"}`}>
            {people || BLANK_LINE}
            {thread.message_count > 1 ? <span className="ml-1 text-sm tabular-nums text-ink-muted">{thread.message_count}</span> : null}
          </span>
          <span className="shrink-0 text-sm tabular-nums text-ink-muted">{format(thread.last_date)}</span>
        </span>
        <span className={`block truncate text-md ${unread ? "text-ink-primary" : "text-ink-secondary"}`}>{thread.subject || t("mail.noSubject")}</span>
        <span className="block truncate text-sm text-ink-muted">{highlight ? <Highlight text={excerpt ?? thread.snippet} words={highlight} /> : (excerpt || thread.snippet || BLANK_LINE)}</span>
        {/* Always there, even empty: every row is one height, which keeps a long list's scrollbar true. */}
          <span className="mt-1 flex min-h-5 items-center gap-2 text-sm text-ink-muted">
            {thread.flagged ? (
              <span role="img" aria-label={t("mail.flagged")} className="text-accent-default">
                <Icon name="starred" className="h-3 w-3" />
              </span>
            ) : null}
            {thread.has_attachments ? (
              <span role="img" aria-label={t("mail.hasAttachments")}>
                <Icon name="attachment" className="h-3 w-3" />
              </span>
            ) : null}
            {/* The eye says whether the AI reads it; the chip why it's here, its full reason on hover. */}
            <span role="img" aria-label={t(why.hidden ? "mail.why.side.hidden" : "mail.why.side.reads", { agent: lead })} className={why.hidden ? "text-ink-faint" : "text-accent-default"}>
              <Icon name={why.hidden ? "keptFromAi" : "readByAi"} className="h-3 w-3" />
            </span>
            {why.chip ? (
              <Tooltip content={reason || why.full || thread.why || why.chip}>
                <span data-testid="thread-folder" className={`truncate rounded-sm px-1 ${why.hidden ? "bg-surface-sunken text-ink-muted" : "bg-accent-default/10 text-ink-secondary"}`}>{why.chip}</span>
              </Tooltip>
            ) : null}
            {/* Labels: the smart folders it's also in, as tags, without moving it (TODO 8). */}
            {(thread.extra_categories ?? []).filter((name) => name && name !== thread.category).map((name) => (
              <span key={name} data-testid="thread-label" className="shrink-0 truncate rounded-sm bg-surface-sunken px-1 text-ink-secondary">{t("mail.label", { name })}</span>
            ))}
            {reason ? <span data-testid="priority-why" className="sr-only">{reason}</span> : null}
          </span>
      </span>
    </Link>
    </ContextMenu>
  );
}

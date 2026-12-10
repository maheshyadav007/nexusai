"use client";

import { useWaitingCount } from "@/ui/client/work";
import { Icon } from "@/ui/icons";
import { AttentionCount } from "@/ui/primitives/AttentionCount";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";
import { WaitingOnYou } from "./TodayScreen";

/** The shield in the top bar: everything waiting for the person, the same as "For your
 *  decision" Today counts and the Approvals tab lists, answered right here. An agent's question counts as much as an
 *  approval does. */
export function WaitingInbox() {
  const count = useWaitingCount();

  return (
    <Popover
      label={t("waiting.title")}
      size="panel"
      trigger={
        // Named by what it shows, the word and its count, so speech and sight agree.
        <Pressable data-testid="waiting-inbox" className="inline-flex items-center gap-2 rounded-md px-2 py-1 text-ink-secondary transition-colors duration-fast hover:bg-hover hover:text-ink-primary">
          <Icon name="approvals" />
          {/* The word, then its count in red: what's waiting is named, not just a badge (2026-12 look). */}
          {/* On a narrow window the word is read out but not shown, so the bar's middle stays free. */}
          <span className="sr-only text-md text-ink-primary lg:not-sr-only">{t("waiting.title")}</span>
          {count ? <AttentionCount value={count} /> : null}
        </Pressable>
      }
    >
      {count ? <WaitingOnYou inPopover /> : <EmptyState done icon="approvals" title={t("waiting.empty.title")} description={t("waiting.empty.description")} />}
    </Popover>
  );
}

"use client";

import { useEffect, useState } from "react";
import { useWaitingCount } from "@/ui/client/work";
import { Icon } from "@/ui/icons";
import { AttentionCount } from "@/ui/primitives/AttentionCount";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";
import { WaitingOnYou } from "./TodayScreen";
import { onOpenWaitingInbox } from "./waitingOpen";

/** The shield in the top bar: everything waiting for the person, the same as "For your
 *  decision" Today counts, and answered right here. An agent's question counts as much as an
 *  approval does. */
export function WaitingInbox() {
  const count = useWaitingCount();
  // Today's "For your decision" count opens it here (2026-11-29).
  const [open, setOpen] = useState(false);
  useEffect(() => onOpenWaitingInbox(() => setOpen(true)), []);
  const label = count ? t("waiting.count", { count }) : t("waiting.title");
  return (
    <Popover
      label={t("waiting.title")}
      size="panel"
      open={open}
      onOpenChange={setOpen}
      trigger={
        <Pressable aria-label={label} data-testid="waiting-inbox" className="inline-flex items-center gap-1 rounded-md p-2 text-ink-secondary transition-colors duration-fast hover:bg-hover hover:text-ink-primary">
          <Icon name="approvals" />
          {count ? <AttentionCount value={count} /> : null}
        </Pressable>
      }
    >
      {count ? <WaitingOnYou inPopover /> : <EmptyState done icon="approvals" title={t("waiting.empty.title")} description={t("waiting.empty.description")} />}
    </Popover>
  );
}

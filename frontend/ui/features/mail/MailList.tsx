"use client";

import { useMailStatus } from "@/ui/client/mail";
import { ButtonLink } from "@/ui/primitives/Button";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { Tooltip } from "@/ui/primitives/Tooltip";
import { t } from "@/ui/strings";

// Up to date is the one good state worth a colour; finished agent work ("done") stays grey.
const TONE = { live: "ok", connecting: "running", syncing: "running", backfilling: "running", offline: "failed", failed: "failed", paused: "idle", off: "idle" } as const;
const ACCOUNT_HREF = "/connectors?connector=email";

/** How sync is going, as a dot beside the list's title. Pointing at it (or Tab) says when it last
 *  checked and what's syncing now; the resting screen stays clean (MA-4). */
export function SyncNotice() {
  const status = useMailStatus();
  const data = status.data;
  if (!data?.account) return null;
  const time = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "");
  const said =
    data.state === "live" ? t("mail.sync.live", { time: time(data.last_check), account: data.account })
    : data.state === "syncing" || data.state === "backfilling" || data.state === "connecting" ? (data.total && (data.done ?? 0) < data.total ? t("mail.sync.progress", { done: (data.done ?? 0).toLocaleString(), total: data.total.toLocaleString() }) : t("mail.sync.syncing"))
    : data.message ?? t(data.state === "paused" ? "accounts.state.paused" : data.state === "off" ? "accounts.state.off" : "accounts.state.offline");
  return (
    <Tooltip content={said}>
      <span role="status" tabIndex={0} aria-label={said} data-testid="sync-dot" className="focus-ring inline-flex shrink-0 items-center rounded-full p-1">
        <StatusDot tone={TONE[data.state]} />
      </span>
    </Tooltip>
  );
}

/** A sync that can't go on says so at once, in words, with Fix: the one sync state that needs the person. */
export function SyncProblem() {
  const status = useMailStatus();
  const state = status.data?.state;
  if (state !== "offline" && state !== "failed") return null;
  return (
    <div role="alert" data-testid="sync-problem" className="m-3 flex shrink-0 items-center gap-3 rounded-lg border border-status-danger bg-surface-page px-3 py-2 shadow-raised">
      <StatusDot tone="failed" />
      <p className="min-w-0 flex-1 text-md text-status-danger">{status.data?.message ?? t(state === "failed" ? "accounts.state.failed" : "mail.sync.offline")}</p>
      <ButtonLink href={ACCOUNT_HREF}>{t("mail.sync.fix")}</ButtonLink>
    </div>
  );
}

export function NoAccount() {
  return <EmptyState icon="inbox" title={t("mail.noAccount.title")} description={t("mail.noAccount.description")} action={<ButtonLink variant="primary" href="/connectors?connector=email">{t("mail.noAccount.action")}</ButtonLink>} />;
}

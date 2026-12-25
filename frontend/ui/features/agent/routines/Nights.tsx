"use client";

import type { NightRun } from "@/ui/client/contracts.generated";
import { useDateTime } from "@/ui/client/format";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";

/** What each night's look back noted, newest first. */
export function Nights({ nights }: { nights: readonly NightRun[] }) {
  const when = useDateTime();
  if (!nights.length) return <EmptyState icon="schedules" title={t("routine.never")} />;
  return (
    <div className="flex flex-col gap-5">
      <ul className="flex flex-col gap-5">
        {nights.map((night) => (
          <li key={night.id} data-testid="night" className="flex flex-col gap-2">
            <p className="text-md font-medium text-ink-primary">{when(night.time)}</p>
            {night.notes?.length ? <ul className="flex flex-col gap-2">{night.notes.map((note, index) => <li key={index} className="text-md text-ink-secondary">{note}</li>)}</ul>
              : <p className={`text-md ${night.state === "failed" ? "text-status-warning" : "text-ink-muted"}`}>{night.state === "failed" ? night.error || t("routines.state.failed") : t(night.state === "running" || night.state === "paused" ? "routines.state.running" : "routine.result.nothing_new")}</p>}
          </li>
        ))}
      </ul>
      <TextLink href="/agent/memory" className="text-md">{t("nav.memory")}</TextLink>
    </div>
  );
}

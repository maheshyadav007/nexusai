"use client";

import { useAgentName, useRunView } from "@/ui/client/work";
import { RunDetail } from "@/ui/features/agent/AgentPage";
import { useDateTime } from "@/ui/client/format";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";

/** "What it was fed": one run, opened from the email, brief, chat answer, Feedback or Activity
 *  row it made (IL-7, IL-9). */
export function RunScreen({ turn }: { turn: number }) {
  const view = useRunView(Number.isInteger(turn) ? turn : null);
  const name = useAgentName();
  const format = useDateTime();
  return (
    <Page label={t("run.title")}>
      <PageHeader title={t("run.title")} />
      {view.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {view.isError ? <ErrorState title={t("run.error")} onRetry={() => void view.refetch()} /> : null}
      {view.data ? (
        <div className="flex flex-col gap-4">
          <p className="text-sm text-ink-muted">
            <TextLink href={`/agent/${encodeURIComponent(view.data.agent)}`}>{name(view.data.agent)}</TextLink> · <span className="tabular-nums">{format(view.data.time)}</span>
          </p>
          <RunDetail view={view.data} />
        </div>
      ) : null}
    </Page>
  );
}

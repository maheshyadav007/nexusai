"use client";


import { useDateTime } from "@/ui/client/format";
import { useActivity, useUndo } from "@/ui/client/work";
import { Button } from "@/ui/primitives/Button";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";

export function ActivityScreen() {
  const activity = useActivity();
  const undo = useUndo();
  const format = useDateTime();
  const rows = activity.data?.items ?? [];
  return (
    <Page label={t("nav.activity")}>
      <PageHeader title={t("nav.activity")} />
      {activity.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {activity.isError ? <ErrorState title={t("activity.error")} onRetry={() => void activity.refetch()} /> : null}
      {activity.isSuccess && rows.length === 0 ? <EmptyState icon="activity" title={t("activity.empty")} /> : null}
      <ul aria-label={t("nav.activity")} className="flex flex-col gap-px">
        {rows.map((item) => (
          <li key={item.id} data-testid="activity" className="flex items-center justify-between gap-3 border-b border-line-subtle py-2">
            <span className="min-w-0">
              <span className="block break-words text-md text-ink-primary">{item.summary}</span>
              <span className="text-sm tabular-nums text-ink-muted">{format(item.time)}</span>
              {item.turn ? <> · <TextLink className="text-sm" href={`/run/${item.turn}`}>{t("run.open")}</TextLink></> : null}
            </span>
            {item.undoable ? <Button loading={undo.isPending} onClick={() => undo.mutate(item.id)}>{t("activity.undo")}</Button> : <span className="shrink-0 text-sm text-ink-muted">{t(item.undone ? "activity.undone" : "activity.notUndoable")}</span>}
          </li>
        ))}
      </ul>
    </Page>
  );
}





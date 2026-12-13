"use client";

import { useKnowledge, useReadMore, useRetryLearning } from "@/ui/client/work";
import { SessionGeneration } from "@/ui/features/agent/SessionGeneration";
import { Button } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";

// One grouped learning call at most for newly discovered groups on a manual click.
const READ_MORE_BATCH = 30;

/** How far the Mail agent has learned from past mail, with Try again and Read more. What it
 *  learned is memory, on the Memory page; the Mail agent's Settings tab shows this. */
export function MailLearning() {
  const knowledge = useKnowledge();
  const readMore = useReadMore();
  const retryLearning = useRetryLearning();
  if (knowledge.isPending) return <Skeleton className="h-6 w-full" />;
  if (knowledge.isError) return <ErrorState title={t("knows.error")} onRetry={() => void knowledge.refetch()} />;
  const data = knowledge.data;
  const reading = data.learning_state === "reading" || data.learning_state === "wrapping";
  return (
    <Card bare title={t("knows.notes")}>
      <div className="flex flex-col gap-3">
        <p data-testid="knows-reading" className="text-sm tabular-nums text-ink-muted">
          {reading ? t("knows.reading", { done: data.learning_done, total: data.learning_total }) : t("knows.read", { judged: data.judged, left: data.conversations_unread })}
        </p>
        <SessionGeneration session="mail-agent" />
        {data.learning_state === "failed" ? <ErrorState title={t("knows.learning.failed")} onRetry={() => retryLearning.mutate()} /> : null}
        <div className="flex flex-wrap items-center gap-3">
          {data.conversations_unread && !reading ? <Button loading={readMore.isPending} onClick={() => readMore.mutate(READ_MORE_BATCH)}>{t("knows.readMore", { count: READ_MORE_BATCH })}</Button> : null}
          <TextLink href="/agent/memory?agent=mail">{t("knows.notes.open")}</TextLink>
        </div>
      </div>
    </Card>
  );
}

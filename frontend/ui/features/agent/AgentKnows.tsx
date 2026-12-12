"use client";

import { useAgentName, useMemory, useRetryLearning } from "@/ui/client/work";
import { Field } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";

import { useState } from "react";
import type { KnowledgeLayer } from "@/ui/client/contracts.generated";
import { useShortDate } from "@/ui/client/format";
import { useThreads } from "@/ui/client/mail";
import { useKnowledge, useMailAgent, useMailPreview, useReadMore, useSaveMailAgent } from "@/ui/client/work";
import { Icon } from "@/ui/icons";
import { Badge } from "@/ui/primitives/Badge";
import { SessionGeneration } from "@/ui/features/agent/SessionGeneration";
import { Button } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { CodeView } from "@/ui/primitives/CodeView";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { ExpandRow } from "@/ui/primitives/ExpandRow";
import { Select } from "@/ui/primitives/Select";
import { SettingRow } from "@/ui/primitives/SettingRow";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Switch } from "@/ui/primitives/Switch";
import { TextView } from "@/ui/primitives/TextView";
import { t, tn, type StringKey } from "@/ui/strings";
import { SourceChip } from "@/ui/features/sources/SourceChip";
import { mailSource } from "@/ui/features/sources/kinds";

// One grouped learning call at most for newly discovered groups on a manual click.
const READ_MORE_BATCH = 30;
const NOT_READ = "";
const TRUST_LABEL: Record<string, StringKey> = { "built-in": "knows.trust.builtIn", yours: "knows.trust.yours", counted: "knows.trust.counted", mixed: "knows.trust.mixed" };
const LAYER_LABEL: Record<string, StringKey> = {
  "System prompt": "knows.layer.system",
  "Who you are": "knows.layer.team",
  "Agent prompt": "knows.layer.agent",
  "About the person": "knows.layer.about",
  "Personalized prompts": "knows.layer.personal",
  "What you corrected": "knows.layer.corrections",
  "How they want the brief": "knows.layer.brief",
  "What the mailbox shows": "knows.layer.mailbox",
  Memory: "knows.layer.memory",
};

export function layerTitle(name: string, agent: string): string {
  const key = LAYER_LABEL[name];
  return key ? t(key, { agent }) : name;
}

function Layers({ layers }: { layers: readonly KnowledgeLayer[] }) {
  const agent = useAgentName()("mail");
  return (
    <ol aria-label={t("knows.layers")} className="flex flex-col gap-2">
      {layers.map((layer, index) => {
        const trust = TRUST_LABEL[layer.trust];
        return (
          <li key={layer.name}>
            <ExpandRow label={t("prompts.open", { title: layerTitle(layer.name, agent) })} testid="knowledge-layer" title={`${index + 1}. ${layerTitle(layer.name, agent)}`} meta={t("knows.layer.size", { count: layer.text.length })} aside={trust ? <Badge>{t(trust)}</Badge> : null}>
              <TextView title={layerTitle(layer.name, agent)} text={layer.text} />
            </ExpandRow>
          </li>
        );
      })}
    </ol>
  );
}

/** What the Mail agent has in memory: its rows and everyone's. A suggestion isn't used yet. */
function MailMemory() {
  const memory = useMemory({ agent: "mail" });
  const rows = (memory.data?.rows ?? []).filter((row) => row.status !== "declined" && !row.expired);
  if (memory.isError) return <ErrorState title={t("knows.error")} onRetry={() => void memory.refetch()} />;
  if (memory.isSuccess && !rows.length) return <EmptyState icon="memory" title={t("knows.notes.empty")} />;
  return (
    <ul className="flex flex-col">
      {rows.map((row) => (
        <li key={row.id} data-testid="learned-note" className="group flex items-start justify-between gap-3 border-t border-line-subtle py-3 first:border-t-0">
          <p className="min-w-0 flex-1 break-words text-md text-ink-primary">{row.text}</p>
          <span className="flex shrink-0 items-center gap-1">
            {row.status === "proposed" ? <Badge>{t("knows.note.suggested")}</Badge> : null}
            <span className="text-sm text-ink-muted opacity-0 transition-opacity duration-fast group-hover:opacity-100 group-focus-within:opacity-100">{row.source}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

function OnItsOwn() {
  const settings = useMailAgent();
  const save = useSaveMailAgent();
  if (!settings.data) return null;
  const change = (part: { morning_brief?: boolean }) => save.mutate({ mode: settings.data.mode, ...part });
  return (
    <Card bare title={t("knows.own.title")} description={t("knows.own.description")}>
      <SettingRow label={t("knows.own.brief")} description={t("knows.own.brief.description")}>
        <Switch hideLabel label={t("knows.own.brief")} checked={settings.data.morning_brief ?? false} onChange={(checked) => change({ morning_brief: checked })} />
      </SettingRow>
    </Card>
  );
}

/** Everything the Mail agent has to go on, so nothing about the person is kept out of sight. */
export function AgentKnows() {
  const knowledge = useKnowledge();
  const readMore = useReadMore();
  const retryLearning = useRetryLearning();
  const format = useShortDate();
  if (knowledge.isPending) return <Skeleton className="h-6 w-full" />;
  if (knowledge.isError) return <ErrorState title={t("knows.error")} onRetry={() => void knowledge.refetch()} />;
  const data = knowledge.data;
  const reading = data.learning_state === "reading" || data.learning_state === "wrapping";
  return (
    <div className="flex flex-col gap-7">
      <Card bare title={t("knows.notes")} description={t("knows.notes.description")}>
        <div className="flex flex-col gap-3">
          <p data-testid="knows-reading" className="text-sm tabular-nums text-ink-muted">
            {reading ? t("knows.reading", { done: data.learning_done, total: data.learning_total }) : t("knows.read", { judged: data.judged, left: data.conversations_unread })}
          </p>
          <SessionGeneration session="mail-agent" />
          {data.learning_state === "failed" ? <ErrorState title={t("knows.learning.failed")} onRetry={() => retryLearning.mutate()} /> : null}
          <MailMemory />
          {data.conversations_unread && !reading ? (
            <div><Button loading={readMore.isPending} onClick={() => readMore.mutate(READ_MORE_BATCH)}>{t("knows.readMore", { count: READ_MORE_BATCH })}</Button></div>
          ) : null}
        </div>
      </Card>
      <Card bare title={t("knows.corrections")} description={t("knows.corrections.description")}>
        {data.corrections.length ? (
          <ul className="flex flex-col">
            {data.corrections.map((item) => (
              <li key={`${item.sender}-${item.field}-${item.value}`} data-testid="knows-correction" className="flex items-baseline justify-between gap-3 border-b border-line-subtle py-2 text-md">
                <span className="min-w-0 truncate text-ink-primary">{t("knows.correction", { sender: item.sender, said: item.said })}</span>
                <span className="shrink-0 text-sm tabular-nums text-ink-muted">{tn("knows.times", item.times)}</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-md text-ink-muted">{t("knows.corrections.empty")}</p>}
      </Card>
      <Card bare title={t("knows.contacts")} description={t("knows.contacts.description")}>
        {data.contacts.length ? (
          <ul className="flex flex-col">
            {data.contacts.map((item) => (
              <li key={item.address} data-testid="knows-contact" className="flex items-baseline justify-between gap-3 border-b border-line-subtle py-2 text-md">
                <span className="min-w-0 truncate text-ink-primary">{item.address}</span>
                <span className="shrink-0 text-sm tabular-nums text-ink-muted">{t("knows.contact", { count: item.written, when: format(item.last) })}</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-md text-ink-muted">{t("knows.contacts.empty")}</p>}
      </Card>
      <OnItsOwn />
      <Card bare title={t("knows.brief")} description={t("knows.brief.description")}>
        {data.brief_reactions?.length ? (
          <ul className="flex flex-col">
            {data.brief_reactions.map((item) => (
              <li key={item.day} data-testid="knows-brief-reaction" className="flex items-baseline gap-3 border-b border-line-subtle py-2 text-md">
                <span className="shrink-0 text-sm tabular-nums text-ink-muted">{format(item.day)}</span>
                {item.rating ? <Icon name={item.rating === "up" ? "like" : "dislike"} className="h-3 w-3 shrink-0 self-center text-ink-secondary" /> : null}
                <span className="min-w-0 break-words text-ink-primary">{item.comment}</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-md text-ink-muted">{t("knows.brief.empty")}</p>}
      </Card>
      <Card bare title={t("knows.layers")} description={t("knows.layers.description")}>
        <Layers layers={data.layers} />
      </Card>
    </div>
  );
}

/** Pick a conversation and see the very text the model would be sent for it. Calls no model. */
export function AgentSees() {
  const threads = useThreads("inbox", null);
  const [chosen, setChosen] = useState(NOT_READ);
  const preview = useMailPreview(chosen ? Number(chosen) : null);
  const rows = (threads.data?.pages ?? []).flatMap((page) => page.threads).slice(0, 40);
  return (
    <div className="flex flex-col gap-4">
      <p className="text-md text-ink-secondary">{t("knows.sees.description")}</p>
      <Select label={t("knows.sees.choose")} placeholder={t("knows.sees.placeholder")} value={chosen} options={rows.map((row) => ({ value: String(row.id), label: row.subject || t("mail.noSubject") }))} onChange={setChosen} />
      {preview.isFetching ? <Skeleton className="h-6 w-full" /> : null}
      {preview.isError ? <ErrorState title={t("knows.error")} onRetry={() => void preview.refetch()} /> : null}
      {preview.data ? (
        <div className="flex flex-col gap-3">
          <p data-testid="knows-tokens" className="text-sm tabular-nums text-ink-muted">{t("knows.sees.tokens", { count: preview.data.approx_tokens })}</p>
          <Layers layers={preview.data.layers} />
          <Card bare title={t("knows.sees.task")}>
            <CodeView label={t("knows.sees.task")} text={`${preview.data.given}\n\n${preview.data.instruction}`} />
          </Card>
        </div>
      ) : null}
    </div>
  );
}

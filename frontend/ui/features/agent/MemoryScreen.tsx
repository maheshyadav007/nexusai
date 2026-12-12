"use client";

import { useEffect, useState } from "react";
import { AgentKnows, AgentSees } from "./AgentKnows";
import type { MemoryRow as MemoryRowData, SaveMemory } from "@/ui/client/contracts.generated";
import { useMemory, useResolveMemory, useSaveMemory } from "@/ui/client/work";
import { Button } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Field } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";
import { TextEditor } from "@/ui/primitives/TextView";
import { Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Tabs } from "@/ui/primitives/Tabs";
import { t } from "@/ui/strings";

function MemoryLine({ row }: { row: MemoryRowData }) {
  const save = useSaveMemory();
  const [text, setText] = useState(row.text);
  useEffect(() => setText(row.text), [row.text]);
  const keep = (changes: Partial<SaveMemory>) => save.mutate({ id: row.id, version: row.version, kind: row.kind, text, agent: row.agent, account: row.account, who: row.who, ...changes });
  return (
    <li data-testid="memory-file" className="flex flex-col gap-2 border-t border-line-subtle py-4 first:border-t-0">
      <p className="text-sm text-ink-muted">{row.agent === "all" ? t("memory.userLevel") : t("memory.agentLevel", { agent: row.agent })} · {row.source}</p>
      <TextEditor label={row.text} value={text} onChange={setText} />
      <div className="flex gap-2">
        <Button loading={save.isPending} disabled={text === row.text} onClick={() => keep({})}>{t("settings.save")}</Button>
        <Button variant="danger" loading={save.isPending} onClick={() => keep({ text: row.text, status: "declined" })}>{t("memory.forget")}</Button>
      </div>
    </li>
  );
}

function MemoryBrowser() {
  const [search, setSearch] = useState("");
  const memory = useMemory();
  const save = useSaveMemory();
  const decide = useResolveMemory();
  const [note, setNote] = useState("");
  const rows = memory.data?.rows ?? [];
  const proposals = rows.filter((row) => row.status === "proposed");
  const words = search.trim().toLowerCase();
  const files = rows.filter((row) => row.status === "active" && (!words || row.text.toLowerCase().includes(words)));
  return (
    <div className="flex flex-col gap-4">
      {proposals.length ? (
        <Card bare title={t("memory.review")} description={t("memory.review.description")}>
          <ul className="flex flex-col gap-3">
            {proposals.map((proposal) => (
              <li key={proposal.id} data-testid="memory-proposal" className="flex flex-col gap-2 border-t border-line-subtle py-3 first:border-t-0">
                <p className="break-words text-md text-ink-primary">{proposal.text}</p>
                <p className="text-sm text-ink-muted">{proposal.source}</p>
                <div className="flex gap-2">
                  <Button variant="primary" onClick={() => decide.mutate({ id: proposal.id, answer: "yes" })}>{t("memory.keep")}</Button>
                  <Button onClick={() => decide.mutate({ id: proposal.id, answer: "no" })}>{t("memory.decline")}</Button>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
      <form
        className="flex items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate({ kind: "fact", text: note }, { onSuccess: () => setNote("") });
        }}
      >
        <div className="min-w-0 flex-1"><Field label={t("memory.add")}>{({ invalid, ...control }) => <Input invalid={invalid} value={note} onChange={(event) => setNote(event.target.value)} {...control} />}</Field></div>
        <Button type="submit" disabled={!note.trim()} loading={save.isPending}>{t("memory.addAction")}</Button>
      </form>
      <Field label={t("memory.search")}>{({ invalid, ...control }) => <Input invalid={invalid} value={search} onChange={(event) => setSearch(event.target.value)} {...control} />}</Field>
      {memory.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {memory.isError ? <ErrorState title={t("memory.error")} onRetry={() => void memory.refetch()} /> : null}
      {memory.isSuccess && files.length === 0 ? <EmptyState icon="memory" title={t("memory.empty")} /> : null}
      <ul aria-label={t("memory.title")} className="flex flex-col gap-2">
        {files.map((row) => <MemoryLine key={row.id} row={row} />)}
      </ul>
    </div>
  );
}

export function MemoryScreen() {
  return (
    <Page label={t("nav.memory")}>
      <PageHeader title={t("nav.memory")} />
      <Tabs defaultValue="knows" label={t("nav.memory")} tabs={[{ value: "knows", label: t("knows.title"), content: <AgentKnows /> }, { value: "memory", label: t("memory.title"), content: <MemoryBrowser /> }, { value: "sees", label: t("knows.sees.title"), content: <AgentSees /> }]} />
    </Page>
  );
}

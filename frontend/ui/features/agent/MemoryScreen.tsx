"use client";

import { newId } from "@/ui/client/browser";
import { useEffect, useState } from "react";
import { AgentKnows, AgentSees, layerTitle } from "./AgentKnows";
import type { MemoryFile, PromptFile } from "@/ui/client/contracts.generated";
import { useDecideMemory, useMemory, usePrompts, useRemoveMemory, useSaveMemory, useSavePrompt, usePromptHistory, useRestorePrompt } from "@/ui/client/work";
import { Button } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { ExpandRow } from "@/ui/primitives/ExpandRow";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Field } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";
import { TextEditor, TextView } from "@/ui/primitives/TextView";
import { Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Tabs } from "@/ui/primitives/Tabs";
import { TextLink } from "@/ui/primitives/TextLink";
import { useDeveloperOptions } from "@/ui/client/settings";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";

/** Everything the agent is sent, in order, as a run builds it. Only your part below is edited. */
function PromptParts({ prompt }: { prompt: PromptFile }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="text-md font-medium text-ink-primary">{t("prompts.full")}</h3>
      <p className="text-sm text-ink-muted">{t("prompts.full.description")}</p>
      <ol aria-label={t("prompts.full.label", { title: prompt.title })} className="flex flex-col gap-2">
        {(prompt.layers ?? []).map((layer, index) => {
          const title = layerTitle(layer.name, prompt.title);
          return (
            <li key={layer.name}>
              <ExpandRow label={t("prompts.open", { title })} testid="prompt-part" title={`${index + 1}. ${title}`} meta={t("knows.layer.size", { count: layer.text.length })}>
                <TextView title={title} text={layer.text} />
              </ExpandRow>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

// Their extra text moved into instructions (preferences step 3); the rest keep an edit box.
const MOVED = new Set(["session", "mail", "daily-prep", "draft-reply"]);

/** What an agent is told, read only, with where its instructions are now kept. */
function PromptView({ prompt, startsOpen }: { prompt: PromptFile; startsOpen: boolean }) {
  return (
    <ExpandRow label={t("prompts.open", { title: prompt.title })} defaultOpen={startsOpen} title={prompt.title} meta={t("prompts.agent.description")}>
      <div className="flex flex-col gap-3">
        <p className="text-sm text-ink-secondary">
          {t("prompts.moved")} <TextLink href="/backoffice?section=agents">{t("settings.section.agents")}</TextLink>
        </p>
        {prompt.layers?.length ? <PromptParts prompt={prompt} /> : null}
      </div>
    </ExpandRow>
  );
}

function PromptEditor({ prompt, startsOpen }: { prompt: PromptFile; startsOpen: boolean }) {
  const toast = useToast();
  const save = useSavePrompt();
  const history = usePromptHistory({kind:prompt.kind,name:prompt.name});
  const restore = useRestorePrompt();
  const [content, setContent] = useState(prompt.content);
  useEffect(() => setContent(prompt.content), [prompt.content]);
  const summary = prompt.content.trim().split("\n")[0];
  return (
    <ExpandRow label={t("prompts.open", { title: prompt.title })} defaultOpen={startsOpen} title={prompt.title} meta={summary || t(prompt.kind === "agent" ? "prompts.agent.description" : "prompts.empty")}>
      <form
        className="flex flex-col gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate({ kind: prompt.kind, name: prompt.name, content }, { onSuccess: () => toast({ title: t("prompts.saved") }) });
        }}
      >
        <details className="text-sm text-ink-secondary"><summary className="focus-ring cursor-pointer">{t("prompts.history")}</summary>
          {history.data?.versions.length === 0 ? <p>{t("prompts.history.empty")}</p> : null}
          {history.data?.versions.map(version => <div key={version.id} className="my-3 border-t border-line-subtle pt-3"><TextView title={version.time} text={version.content} /><Button loading={restore.isPending} onClick={() => restore.mutate({kind:prompt.kind,name:prompt.name,version:version.id})}>{t("prompts.restore")}</Button></div>)}
          {history.isError || restore.isError ? <ErrorState title={t("prompts.error")} /> : null}
        </details>
        {prompt.layers?.length ? <PromptParts prompt={prompt} /> : prompt.base ? (
          <details className="text-sm text-ink-secondary">
            <summary className="focus-ring cursor-pointer rounded-sm">{t("prompts.base")}</summary>
            <div className="mt-2"><TextView title={t("prompts.base")} text={prompt.base} /></div>
          </details>
        ) : null}
        {prompt.kind === "agent" ? <p className="text-sm text-ink-muted">{t("prompts.yours.description")}</p> : null}
        <TextEditor label={prompt.title} rows={10} value={content} onChange={setContent} />
        <div><Button type="submit" loading={save.isPending} disabled={content === prompt.content}>{t("settings.save")}</Button></div>
      </form>
    </ExpandRow>
  );
}

export function PromptsEditor({ only }: { only?: readonly string[] }) {
  const prompts = usePrompts();
  if (prompts.isPending) return <Skeleton className="h-6 w-full" />;
  if (prompts.isError) return <ErrorState title={t("prompts.error")} onRetry={() => void prompts.refetch()} />;
  const shown = prompts.data.prompts.filter((prompt) => !only || only.includes(prompt.name));
  const row = (prompt: PromptFile) =>
    MOVED.has(prompt.name) ? <PromptView key={`${prompt.kind}-${prompt.name}`} prompt={prompt} startsOpen={Boolean(only)} /> : <PromptEditor key={`${prompt.kind}-${prompt.name}`} prompt={prompt} startsOpen={Boolean(only)} />;
  if (only) return <div className="flex flex-col gap-2">{shown.map(row)}</div>;
  const groups = [
    { key: "agents", title: t("prompts.group.agents"), rows: shown.filter((prompt) => prompt.group === "agents") },
    { key: "schedules", title: t("prompts.group.schedules"), rows: shown.filter((prompt) => prompt.group === "schedules") },
  ];
  return (
    <div className="flex flex-col gap-6">
      {groups.filter((group) => group.rows.length).map((group) => (
        <section key={group.key} aria-label={group.title} className="flex flex-col gap-2">
          <h2 className="text-lg font-medium text-ink-primary">{group.title}</h2>
          {group.rows.map(row)}
        </section>
      ))}
    </div>
  );
}

function MemoryRow({ file }: { file: MemoryFile }) {
  const save = useSaveMemory();
  const remove = useRemoveMemory();
  const [content, setContent] = useState(file.content);
  useEffect(() => setContent(file.content), [file.content]);
  return (
    <li data-testid="memory-file" className="flex flex-col gap-2 border-t border-line-subtle py-4 first:border-t-0">
      <p className="text-sm text-ink-muted">{file.agent ? t("memory.agentLevel", { agent: file.agent }) : t("memory.userLevel")} · {file.name}</p>
      <TextEditor label={file.name} value={content} onChange={setContent} />
      <div className="flex gap-2">
        <Button loading={save.isPending} disabled={content === file.content} onClick={() => save.mutate({ path: file.path, name: file.name, content })}>{t("settings.save")}</Button>
        <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate(file.path)}>{t("memory.forget")}</Button>
      </div>
    </li>
  );
}

function MemoryBrowser() {
  const [search, setSearch] = useState("");
  const memory = useMemory(search);
  const save = useSaveMemory();
  const decide = useDecideMemory();
  const [note, setNote] = useState("");
  const files = memory.data?.files ?? [];
  const proposals = memory.data?.proposals ?? [];
  return (
    <div className="flex flex-col gap-4">
      {proposals.length ? (
        <Card bare title={t("memory.review")} description={t("memory.review.description")}>
          <ul className="flex flex-col gap-3">
            {proposals.map((proposal) => (
              <li key={proposal.id} data-testid="memory-proposal" className="flex flex-col gap-2 border-t border-line-subtle py-3 first:border-t-0">
                <p className="break-words text-md text-ink-primary">{proposal.text}</p>
                <p className="text-sm text-ink-muted">{proposal.agent}</p>
                <div className="flex gap-2">
                  <Button variant="primary" onClick={() => decide.mutate({ id: proposal.id, accept: true })}>{t("memory.keep")}</Button>
                  <Button onClick={() => decide.mutate({ id: proposal.id, accept: false })}>{t("memory.decline")}</Button>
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
          save.mutate({ name: `note-${newId().slice(0, 8)}`, content: note }, { onSuccess: () => setNote("") });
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
        {files.map((file) => <MemoryRow key={file.path} file={file} />)}
      </ul>
    </div>
  );
}

export function MemoryScreen() {
  // Once instructions moved to Settings › Your agents, what's left here is for developers.
  const developer = useDeveloperOptions();
  const prompts = developer ? [{ value: "prompts", label: t("prompts.title"), content: <PromptsEditor /> }] : [];
  return (
    <Page label={t("nav.memory")}>
      <PageHeader title={t("nav.memory")} />
      <Tabs defaultValue="knows" label={t("nav.memory")} tabs={[{ value: "knows", label: t("knows.title"), content: <AgentKnows /> }, ...prompts, { value: "memory", label: t("memory.title"), content: <MemoryBrowser /> }, { value: "sees", label: t("knows.sees.title"), content: <AgentSees /> }]} />
    </Page>
  );
}

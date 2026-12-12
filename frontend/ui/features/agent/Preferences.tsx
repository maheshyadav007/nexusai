"use client";

import { useState } from "react";
import type { MemoryRow, PreviewMemory, SaveMemory } from "@/ui/client/contracts.generated";
import { useMemoryHistory, useMemoryPreview, useResolveMemory, useRestoreMemory, useSaveMemory, useSimulateMemory } from "@/ui/client/work";
import { Button } from "@/ui/primitives/Button";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Field } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";
import { Select } from "@/ui/primitives/Select";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { TextEditor } from "@/ui/primitives/TextView";
import { GenerationSurface } from "@/ui/primitives/GenerationSurface";
import { useMailAccounts } from "@/ui/client/mail";
import { useLeadName } from "@/ui/client/home";
import { t } from "@/ui/strings";
import { SourceChip } from "@/ui/features/sources/SourceChip";
import { mailSource } from "@/ui/features/sources/kinds";

/** Who an instruction is for: an agent's id, with the label it had as a "purpose". */
export const FOR_AGENT = [
  ["all", "all"],
  ["session", "lead"],
  ["mail", "mail"],
  ["draft-reply", "draft"],
  ["daily-prep", "brief"],
] as const;

export function PreferenceHistory({ item }: { item: MemoryRow }) {
  const history = useMemoryHistory(item.id);
  const restore = useRestoreMemory();
  return <div className="flex flex-col gap-3">
    {history.isPending ? <Skeleton className="h-6 w-full" /> : null}
    {history.isError || restore.isError ? <ErrorState title={t("preferences.failed")} /> : null}
    {history.data?.versions.map(version => <div key={version.version} className="flex flex-col gap-2 border-t border-line-subtle pt-3">
      <p className="text-sm text-ink-muted">{t("preferences.version", { version: version.version })} · {version.status}</p>
      <p className="whitespace-pre-wrap text-md text-ink-primary">{version.text}</p>
      {version.version !== item.version ? <div><Button loading={restore.isPending} onClick={() => restore.mutate({id:item.id, version:item.version, to_version:version.version})}>{t("preferences.restore")}</Button></div> : null}
    </div>)}
  </div>;
}

export function PreferenceEditor({ item, onSaved }: { item?: MemoryRow; onSaved?: () => void }) {
  const lead = useLeadName();
  const save = useSaveMemory();
  const resolve = useResolveMemory();
  const preview = useMemoryPreview();
  const simulate = useSimulateMemory();
  const accounts = useMailAccounts();
  const [text, setText] = useState(item?.text ?? "");
  const [agent, setAgent] = useState(item?.agent ?? "all");
  const [account, setAccount] = useState(item?.account ?? "");
  const [sender, setSender] = useState(item?.who?.[0] ?? "");
  const [expires, setExpires] = useState(item?.expires_at?.slice(0,10) ?? "");
  const scope = (): PreviewMemory => ({
    ...(item ? {id:item.id} : {}), text:text.trim(), agent, account:account.trim() || null, who:sender.trim() ? [sender.trim()] : [],
  });
  const value = (status: SaveMemory["status"] = "active"): SaveMemory => ({
    ...scope(), ...(item ? {version:item.version} : {}), kind:item?.kind ?? "instruction",
    expires_at:expires ? `${expires}T23:59:59Z` : null, status,
  });
  const current = JSON.stringify(scope());
  const scopeIsCurrent = preview.variables && JSON.stringify(preview.variables) === current;
  const simulationIsCurrent = simulate.variables && JSON.stringify(simulate.variables) === current;
  const proposed = item?.status === "proposed";
  const done = { onSuccess: onSaved };
  return <form className="flex flex-col gap-3" onSubmit={event => {event.preventDefault(); if (proposed && item) resolve.mutate({id:item.id, answer:"edit", text:text.trim()}, done); else save.mutate(value(), done);}}>
    <TextEditor label={t("preferences.instruction")} value={text} onChange={setText} rows={3} />
    <Select label={t("preferences.purpose")} value={agent} onChange={setAgent} options={FOR_AGENT.map(([id, purpose]) => ({value:id,label:t(`preferences.purpose.${purpose}`, { agent: lead })}))} />
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      <Field label={t("preferences.account")} hint={t("preferences.account.hint")}>{({invalid,id}) => <Select id={id} invalid={invalid} value={account || "all"} onChange={next => setAccount(next === "all" ? "" : next)} options={[{value:"all",label:t("preferences.account.all")},...(accounts.data?.accounts ?? []).map(entry => ({value:entry.name,label:entry.profile.label || entry.name}))]} />}</Field>
      <Field label={t("preferences.sender")} hint={t("preferences.sender.hint")}>{({invalid,...control}) => <Input {...control} invalid={invalid} value={sender} onChange={event => setSender(event.target.value)} />}</Field>
      <Field label={t("preferences.expires")} hint={t("preferences.expires.hint")}>{({invalid,...control}) => <Input {...control} invalid={invalid} type="date" value={expires} onChange={event => setExpires(event.target.value)} />}</Field>
    </div>
    {preview.data && scopeIsCurrent ? <div role="status" className="rounded-md border border-line-subtle p-3 text-sm text-ink-secondary"><p>{t("preferences.preview.count", {matched:preview.data.matched,total:preview.data.total})}</p><p>{t("preferences.preview.hint")}</p><ul className="mt-2 list-inside list-disc">{preview.data.examples.map((subject,index) => <li key={index}>{subject}</li>)}</ul></div> : null}
    {simulate.isPending ? <GenerationSurface phase={simulate.phase} label={t("preferences.simulating")} placeholder /> : null}
    {simulate.data && simulationIsCurrent ? <div className="flex flex-col gap-3 rounded-md border border-line-subtle p-3"><p className="text-sm text-ink-muted">{t("preferences.simulation.hint")}</p>{simulate.data.decisions.length === 0 ? <p>{t("preferences.simulation.empty")}</p> : null}{simulate.data.decisions.map(result => <div key={result.thread} className="border-t border-line-subtle pt-3"><SourceChip source={{ ...mailSource(result.thread), title: result.subject }} /><p className="text-sm text-ink-secondary">{result.before} → {result.after}</p><p className="text-md text-ink-primary">{result.reason}</p></div>)}</div> : null}
    {simulate.isError ? <ErrorState title={t("preferences.failed")} description={simulate.error.message} /> : null}
    {save.isError || resolve.isError || preview.isError ? <ErrorState title={t("preferences.failed")} description={save.error?.message ?? resolve.error?.message ?? preview.error?.message} /> : null}
    <div className="flex flex-wrap gap-2">
      <Button type="submit" variant="primary" disabled={!text.trim()} loading={save.isPending || resolve.isPending}>{t(proposed ? "preferences.approve" : "preferences.save")}</Button>
      <Button disabled={!text.trim()} loading={preview.isPending} onClick={() => preview.mutate(scope())}>{t("preferences.preview")}</Button>
      {agent === "mail" || agent === "all" ? <Button variant="ai" disabled={!text.trim()} loading={simulate.isPending} onClick={() => simulate.mutate(scope())}>{t("preferences.simulate")}</Button> : null}
      {proposed && item ? <Button loading={resolve.isPending} onClick={() => resolve.mutate({id:item.id, answer:"no"}, done)}>{t("preferences.decline")}</Button> : item?.status === "active" ? <Button loading={save.isPending} onClick={() => save.mutate(value("declined"), done)}>{t("preferences.retire")}</Button> : null}
    </div>
  </form>;
}

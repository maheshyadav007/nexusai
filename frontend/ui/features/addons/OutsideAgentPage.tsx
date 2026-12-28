"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import type { McpCall, UpdateMcpConnection } from "@/ui/client/contracts.generated";
import { useShortDate } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { useCategories } from "@/ui/client/mail";
import { useMcpCalls, useMcpConnections, useRemoveMcpConnection, useUpdateMcpConnection } from "@/ui/client/mcp";
import { Icon, type IconName } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { Dialog } from "@/ui/primitives/Dialog";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Page, PageHeader } from "@/ui/primitives/Page";
import { Popover } from "@/ui/primitives/Popover";
import { Select, SelectButton } from "@/ui/primitives/Select";
import { SettingRow } from "@/ui/primitives/SettingRow";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Switch } from "@/ui/primitives/Switch";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import { accessBody, accessOf } from "./agentAccess";
import { AgentSetup } from "./ConnectAgent";
import { accessWords, FolderAccess } from "./FolderAccess";

const DAYS = ["all", "365", "90", "30"] as const;
const FIRST_SHOWN = 8;

/** One request in plain words: Searched “PLM release” · 6 found. */
function said(call: McpCall): { icon: IconName; what: string } {
  if (call.error) return { icon: "error", what: t("outside.log.failed", { tool: call.tool, error: call.error }) };
  let asked: Record<string, unknown> = {};
  // A very long request is kept cut short, so it may not read back.
  try { asked = JSON.parse(call.asked) as Record<string, unknown>; } catch { /* said without its words */ }
  const count = call.results;
  switch (call.tool) {
    case "list_folders": return { icon: "folder", what: t("outside.log.list_folders", { count }) };
    case "list_mail": return { icon: "allMail", what: asked.folder ? t("outside.log.list_mail.in", { name: String(asked.folder), count }) : t("outside.log.list_mail", { count }) };
    case "search_mail": return { icon: "search", what: t("outside.log.search_mail", { words: String(asked.query ?? "…"), count }) };
    case "read_thread": return { icon: "allMail", what: call.subject ? t("outside.log.read_thread", { subject: call.subject }) : t("outside.log.read_thread.gone") };
    case "list_documents": return { icon: "file", what: asked.query ? t("outside.log.list_documents.words", { words: String(asked.query), count }) : t("outside.log.list_documents", { count }) };
    case "read_document": return { icon: "file", what: call.subject ? t("outside.log.read_document", { subject: call.subject }) : t("outside.log.read_document.none") };
    case "list_tasks": return { icon: "tasks", what: t(asked.status === "done" ? "outside.log.tasks.done" : "outside.log.tasks.open", { count }) };
    default: return { icon: "agent", what: call.tool };
  }
}

function Recent({ id }: { id: number }) {
  const { data, isPending } = useMcpCalls(id);
  const when = useShortDate();
  const [all, setAll] = useState(false);
  const calls = data?.calls ?? [];
  return (
    <section aria-label={t("outside.recent")} className="flex flex-col">
      <h2 className="text-md font-medium text-ink-primary">{t("outside.recent")}</h2>
      {isPending ? <Skeleton className="h-6 w-full" /> : calls.length ? (
        <ul className="divide-y divide-line-subtle pt-1">
          {(all ? calls : calls.slice(0, FIRST_SHOWN)).map((call) => {
            const { icon, what } = said(call);
            return (
              <li key={call.id} data-testid="outside-call" className="flex items-center gap-3 py-2 text-md text-ink-primary">
                <Icon name={icon} className="h-4 w-4 shrink-0 text-ink-muted" />
                <span className="min-w-0 flex-1 truncate">{what}</span>
                <span className="shrink-0 text-sm tabular-nums text-ink-muted">{when(call.time)}</span>
              </li>
            );
          })}
        </ul>
      ) : <p className="pt-1 text-sm text-ink-muted">{t("outside.recent.none")}</p>}
      {calls.length > FIRST_SHOWN ? <div><Button variant="quiet" onClick={() => setAll(!all)}>{all ? t("addons.showFewer") : t("addons.showAll", { count: calls.length })}</Button></div> : null}
    </section>
  );
}

/** One agent that uses NexusAI: what it may read, and what it asked for. */
export function OutsideAgentPage({ id }: { id: number }) {
  const router = useRouter();
  const toast = useToast();
  const lead = useLeadName();
  const connections = useMcpConnections();
  const categories = useCategories();
  const update = useUpdateMcpConnection();
  const remove = useRemoveMcpConnection();
  const [removing, setRemoving] = useState(false);
  const failed = (error: Error) => toast({ title: error.message, tone: "danger" });
  const agent = connections.data?.connections.find((item) => item.id === id);
  if (!agent) {
    return (
      <Page label={t("nav.addons")}>
        <PageHeader title={t("nav.addons")} />
        {connections.isPending ? <Skeleton className="h-7 w-full" /> : connections.isError ? <ErrorState title={t("outside.failed")} onRetry={() => void connections.refetch()} /> : <EmptyState icon="agent" title={t("outside.gone")} />}
      </Page>
    );
  }
  const all = categories.data?.categories ?? [];
  const access = accessOf(agent, all);
  const change = (next: Omit<UpdateMcpConnection, "id">) => update.mutate({ id, ...next }, { onError: failed });
  return (
    <Page label={agent.name}>
      <PageHeader title={agent.name} menu={[{ id: "remove", label: t("outside.remove"), icon: "trash", danger: true, onSelect: () => setRemoving(true) }]} rename={{ label: t("outside.rename"), save: (name) => change({ name }) }} action={agent.connected ? <Switch label={t("addons.switch", { name: agent.name })} hideLabel checked={agent.on} onChange={(on) => change({ on })} /> : null} />
      <div className="flex flex-col gap-5">
        <Card title={t("outside.setup.title")}><div className="pt-4"><AgentSetup agent={agent} /></div></Card>
        <Card title={t("outside.mail")} aside={<Switch label={t("outside.mail")} hideLabel checked={agent.mail} onChange={(mail) => change({ mail })} />}>
          <div className="divide-y divide-line-subtle pt-4">
            <SettingRow label={t("outside.folders")}>
              <Popover size="pick" label={t("outside.folders")} trigger={<SelectButton label={t("outside.folders")} disabled={!categories.data}>{accessWords(access, all, lead) || t("outside.none")}</SelectButton>}>
                <FolderAccess access={access} categories={all} onChange={(next) => change(accessBody(next, all))} />
              </Popover>
            </SettingRow>
            <SettingRow label={t("outside.back")}>
              <Select label={t("outside.back")} value={String(agent.days ?? "all")} options={DAYS.map((value) => ({ value, label: t(`outside.days.${value}`) }))} onChange={(value) => change({ days: value === "all" ? null : (Number(value) as 30 | 90 | 365) })} />
            </SettingRow>
            <SettingRow label={t("outside.attachments")}>
              <Switch label={t("outside.attachments")} hideLabel checked={agent.attachments} onChange={(attachments) => change({ attachments })} />
            </SettingRow>
          </div>
        </Card>
        <Card title={t("outside.tasks")} description={t("outside.tasks.what")} aside={<Switch label={t("outside.tasks")} hideLabel checked={agent.tasks} onChange={(tasks) => change({ tasks })} />}>{null}</Card>
        <Recent id={id} />
      </div>
      <Dialog title={t("outside.remove.title", { name: agent.name })} description={t("outside.remove.what")} open={removing} onOpenChange={setRemoving}>
        <div className="flex justify-end gap-2">
          <Button variant="quiet" onClick={() => setRemoving(false)}>{t("outside.keep")}</Button>
          <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate(id, { onSuccess: () => router.replace("/addons"), onError: failed })}>{t("outside.remove")}</Button>
        </div>
      </Dialog>
    </Page>
  );
}

"use client";

import { useState } from "react";
import { copyText } from "@/ui/client/browser";
import type { MailCategory, McpConnection } from "@/ui/client/contracts.generated";
import { useShortDate } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { useCategories } from "@/ui/client/mail";
import { useConnectMcpConnection, useMcpConnections, useMcpSetup, useUpdateMcpConnection } from "@/ui/client/mcp";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Segmented } from "@/ui/primitives/Segmented";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import type { Item } from "./AddOnsScreen";
import { accessOf } from "./agentAccess";
import { accessWords } from "./FolderAccess";

const DAY = 86_400_000;
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** The agents that use NexusAI, as rows for Integrations: "Read by Posty, tasks · Used 14:10". */
export function useOutsideAgents(): Item[] {
  const { data } = useMcpConnections();
  const categories = useCategories();
  const lead = useLeadName();
  const update = useUpdateMcpConnection();
  const toast = useToast();
  const short = useShortDate();
  const all: readonly MailCategory[] = categories.data?.categories ?? [];
  const used = ({ connected, last_used: at }: McpConnection) => {
    if (!connected) return t("outside.notConnected");
    if (!at) return t("outside.unused");
    return new Date(at).toDateString() === new Date(Date.now() - DAY).toDateString() ? t("outside.used.yesterday") : t("outside.used", { when: short(at) });
  };
  const reads = (item: McpConnection) => capital([item.mail ? accessWords(accessOf(item, all), all, lead) : "", item.tasks ? t("outside.reads.tasks") : ""].filter(Boolean).join(", ")) || t("outside.none");
  return (data?.connections ?? []).map((item) => ({
    key: `outside-${item.id}`,
    kind: "outside",
    title: item.name,
    sub: item.problem ?? `${reads(item)} · ${used(item)}`,
    ...(item.problem ? { dot: "failed" as const } : {}),
    badges: [],
    active: item.on,
    icon: "agent",
    action: <CopySetup agent={item} />,
    ...(item.connected ? { on: { checked: item.on, change: (on: boolean) => update.mutate({ id: item.id, on }, { onError: (error) => toast({ title: error.message, tone: "danger" }) }) } } : {}),
    href: `/addons/agent/${item.id}`,
  }));
}

type Way = "stdio" | "http";
const HIDDEN = "nxa_••••••••";

/** The lines to paste into the other agent, for either way it can connect. They're always here, the
 *  key in dots until a copy fails and the lines have to be selected by hand. The first copy makes
 *  the key. */
export function AgentSetup({ agent }: { agent: McpConnection }) {
  const toast = useToast();
  const setup = useMcpSetup(agent.id);
  const connect = useConnectMcpConnection();
  const update = useUpdateMcpConnection();
  const [way, setWay] = useState<Way>(agent.network ? "http" : "stdio");
  const [shown, setShown] = useState(false);
  const failed = (error: Error) => toast({ title: error.message, tone: "danger" });
  if (setup.isError) return <ErrorState title={t("outside.setup.failed")} onRetry={() => void setup.refetch()} />;
  if (!setup.data) return <Skeleton className="h-7 w-full" />;
  const { key } = setup.data;
  // Copied while keys weren't kept, and not used since.
  const lost = agent.connected && !key;
  const copy = async () => {
    try {
      const lines = key ? setup.data : (await connect.mutateAsync({ id: agent.id, replace: lost }), (await setup.refetch({ throwOnError: true })).data!);
      await copyText(lines[way]).then(() => toast({ title: t("outside.copied") }), () => { setShown(true); toast({ title: t("outside.copyFailed"), tone: "danger" }); });
    } catch (error) {
      failed(error as Error);
    }
  };
  return (
    <div className="flex flex-col gap-3">
      {agent.problem ? <p role="alert" className="text-sm text-status-danger">{agent.problem}</p> : null}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented label={t("outside.way")} hideLabel value={way} options={[{ value: "stdio", label: t("outside.way.stdio") }, { value: "http", label: t("outside.way.http") }]} onChange={setWay} />
        <Button variant={agent.connected ? "secondary" : "primary"} loading={connect.isPending} disabled={update.isPending || setup.isFetching} onClick={() => void copy()}><Icon name="copy" className="h-4 w-4" />{t(lost ? "outside.newKey" : "outside.copy")}</Button>
      </div>
      {way === "http" ? (
        <div className="flex flex-col gap-1">
          <Segmented label={t("outside.from")} value={agent.network ? "any" : "this"} options={[{ value: "this", label: t("outside.from.this") }, { value: "any", label: t("outside.from.any") }]} onChange={(from) => update.mutate({ id: agent.id, network: from === "any" }, { onError: failed })} />
          {agent.network ? <p className="text-sm text-ink-muted">{t("outside.from.warning")}</p> : null}
        </div>
      ) : null}
      {lost ? <p className="text-sm text-ink-muted">{t("outside.lost")}</p> : null}
      <pre aria-label={t("outside.setup")} className="whitespace-pre-wrap break-all rounded-md border border-line-subtle bg-surface-raised p-4 font-mono text-sm text-ink-primary">{key && !shown ? setup.data[way].replace(key, HIDDEN) : setup.data[way]}</pre>
    </div>
  );
}

/** The same lines from the agent's row, there whether it's connected or not. */
function CopySetup({ agent }: { agent: McpConnection }) {
  return (
    <Dialog title={t("outside.setup")} trigger={<Button variant="secondary"><Icon name="copy" className="h-4 w-4" />{t("outside.copy")}</Button>}>
      <AgentSetup agent={agent} />
    </Dialog>
  );
}

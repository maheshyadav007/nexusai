"use client";

import { useState } from "react";
import { copyText } from "@/ui/client/browser";
import type { MailCategory, McpConnection } from "@/ui/client/contracts.generated";
import { useShortDate } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { useCategories } from "@/ui/client/mail";
import { useConnectMcpConnection, useMcpConnections, useUpdateMcpConnection } from "@/ui/client/mcp";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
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
    sub: `${reads(item)} · ${used(item)}`,
    badges: [],
    active: item.on,
    icon: "agent",
    // Always there, since the window with its key outlives the button.
    action: <CopySetup agent={item} />,
    ...(item.connected ? { on: { checked: item.on, change: (on: boolean) => update.mutate({ id: item.id, on }, { onError: (error) => toast({ title: error.message, tone: "danger" }) }) } } : {}),
    href: `/addons/agent/${item.id}`,
  }));
}

/** Connects an agent in one step: makes its key, copies the lines to paste into it, and shows them
 *  this once, so a copy that failed loses nothing. Once it's connected there's no button. */
export function CopySetup({ agent, primary = false }: { agent: McpConnection; primary?: boolean }) {
  const toast = useToast();
  const connect = useConnectMcpConnection();
  const [open, setOpen] = useState(false);
  const setup = connect.data?.setup ?? "";
  const copy = (text: string) => copyText(text).then(() => toast({ title: t("outside.copied") }), () => toast({ title: t("outside.copyFailed"), tone: "danger" }));
  const start = () => connect.mutate(agent.id, {
    onSuccess: (added) => { setOpen(true); void copy(added.setup); },
    onError: (error) => toast({ title: error.message, tone: "danger" }),
  });
  return (
    <>
      {agent.connected ? null : <Button variant={primary ? "primary" : "secondary"} loading={connect.isPending} onClick={start}><Icon name="copy" className="h-4 w-4" />{t("outside.copy")}</Button>}
      <Dialog title={t("outside.setup")} description={t("outside.once")} open={open} onOpenChange={(next) => { setOpen(next); if (!next) connect.reset(); }}>
        <div className="flex flex-col gap-4">
          <pre aria-label={t("outside.setup")} className="whitespace-pre-wrap break-all rounded-md bg-surface-sunken p-4 font-mono text-sm text-ink-primary">{setup}</pre>
          <div className="flex justify-end gap-2">
            <Button variant="quiet" onClick={() => void copy(setup)}><Icon name="copy" className="h-4 w-4" />{t("outside.copyAgain")}</Button>
            <Button variant="primary" onClick={() => { setOpen(false); connect.reset(); }}>{t("outside.done")}</Button>
          </div>
        </div>
      </Dialog>
    </>
  );
}

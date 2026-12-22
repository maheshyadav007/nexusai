"use client";

import { useEffect, useState } from "react";
import { copyText } from "@/ui/client/browser";
import type { McpConnection } from "@/ui/client/contracts.generated";
import { useShortDate } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { useCategories } from "@/ui/client/mail";
import { useAddMcpConnection, useMcpConnections, useUpdateMcpConnection } from "@/ui/client/mcp";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { Field, type FieldStatus } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";
import { SheetOption, StepSheet } from "@/ui/primitives/StepSheet";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import type { Item } from "./AddOnsScreen";
import { accessBody, FIRST_ACCESS, type Access } from "./agentAccess";
import { accessWords, FolderAccess } from "./FolderAccess";

const DAY = 86_400_000;
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** The agents that use NexusAI, as rows for Integrations: "Mail, tasks · Used 14:10". */
export function useOutsideAgents(): Item[] {
  const { data } = useMcpConnections();
  const update = useUpdateMcpConnection();
  const toast = useToast();
  const short = useShortDate();
  const used = (at: string | null) => {
    if (!at) return t("outside.unused");
    return new Date(at).toDateString() === new Date(Date.now() - DAY).toDateString() ? t("outside.used.yesterday") : t("outside.used", { when: short(at) });
  };
  const reads = (item: McpConnection) => capital([...(item.mail ? [t("outside.reads.mail")] : []), ...(item.tasks ? [t("outside.reads.tasks")] : [])].join(", ")) || t("outside.none");
  return (data?.connections ?? []).map((item) => ({
    key: `outside-${item.id}`,
    kind: "outside",
    title: item.name,
    sub: `${reads(item)} · ${used(item.last_used)}`,
    badges: [],
    active: item.on,
    icon: "agent",
    on: { checked: item.on, change: (on) => update.mutate({ id: item.id, on }, { onError: (error) => toast({ title: error.message, tone: "danger" }) }) },
    href: `/addons/agent/${item.id}`,
  }));
}

/** Connects another agent: its name, what it may read, then the lines to paste into it. */
export function ConnectAgent({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const agent = useLeadName();
  const toast = useToast();
  const categories = useCategories();
  const connections = useMcpConnections();
  const add = useAddMcpConnection();
  const all = categories.data?.categories ?? [];
  const [step, setStep] = useState(0);
  const [name, setName] = useState("");
  const [access, setAccess] = useState<Access>(FIRST_ACCESS);
  const [tasks, setTasks] = useState(true);
  const { reset } = add;
  useEffect(() => {
    if (!open) return;
    setStep(0);
    setName("");
    setAccess(FIRST_ACCESS);
    setTasks(true);
    reset();
  }, [open, reset]);
  const clean = name.trim().replace(/\s+/g, " ");
  const setup = add.data?.setup;
  const taken = (connections.data?.connections ?? []).some((item) => item.name.toLocaleLowerCase() === clean.toLocaleLowerCase());
  const status: FieldStatus | undefined = !clean || setup ? undefined : taken ? { label: t("folder.new.exists"), tone: "danger" } : { label: t("folder.new.available"), tone: "ok" };
  const named = Boolean(clean) && !taken;
  const mail = accessWords(access, all, agent);
  const said = [mail, ...(tasks ? [t("outside.reads.tasks")] : [])].filter(Boolean).join(", ");
  const connect = () => add.mutate({ name: clean, mail: Boolean(mail), tasks, ...accessBody(access, all) }, { onSuccess: () => setStep(2) });
  const copy = () => copyText(setup ?? "").then(() => toast({ title: t("outside.copied") }), () => toast({ title: t("outside.copyFailed"), tone: "danger" }));
  return (
    <StepSheet title={t("outside.connect")} testId="connect-agent" open={open} onOpenChange={onOpenChange} step={step} onStep={setStep} steps={[
      // Once it's connected there's no going back: its own page changes it from then on.
      { name: t("outside.step.name"), disabled: Boolean(setup), content: (
        <Field label={t("outside.step.name")} {...(status ? { status } : {})}>
          {({ invalid, ...control }) => <Input autoFocus invalid={invalid} ok={status?.tone === "ok"} value={name} maxLength={64} onChange={(event) => setName(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && named) setStep(1); }} {...control} />}
        </Field>
      ) },
      { name: t("outside.step.access"), disabled: !named || Boolean(setup), content: (
        <>
          <FolderAccess key={String(open)} access={access} categories={all} onChange={setAccess} />
          <h3 className="px-2 pb-1 pt-3 text-sm text-ink-muted">{t("outside.tasks")}</h3>
          <SheetOption label={t("outside.tasks.what")} picked={tasks} multiple onPick={() => setTasks(!tasks)} />
        </>
      ) },
      { name: t("outside.step.connect"), disabled: !setup, content: (
        <pre aria-label={t("outside.setup")} className="whitespace-pre-wrap break-all rounded-md bg-surface-sunken p-4 font-mono text-sm text-ink-primary">{setup}</pre>
      ) },
    ]} footer={(
      <>
        {add.error ? <span role="alert" className="min-w-0 flex-1 text-sm text-status-danger">{add.error.message}</span> : <span className="min-w-0 flex-1 truncate text-sm text-ink-muted">{step === 1 ? said || t("outside.none") : step === 2 ? t("outside.once") : null}</span>}
        {step === 0 ? <Button variant="primary" disabled={!named} onClick={() => setStep(1)}>{t("steps.next")}</Button> : null}
        {step === 1 ? <Button variant="quiet" onClick={() => setStep(0)}>{t("steps.back")}</Button> : null}
        {step === 1 ? <Button variant="primary" disabled={!said || !named || categories.isPending} loading={add.isPending} onClick={connect}>{t("outside.go")}</Button> : null}
        {step === 2 ? <Button variant="quiet" onClick={() => onOpenChange(false)}>{t("outside.done")}</Button> : null}
        {step === 2 ? <Button variant="primary" onClick={() => void copy()}><Icon name="copy" className="h-4 w-4" />{t("outside.copy")}</Button> : null}
      </>
    )} />
  );
}

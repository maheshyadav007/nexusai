"use client";

import { ApiRequestError } from "@/ui/client/api";
import type { BudgetSettings, ContextProfile, ContextSettings, MailAgentSettings } from "@/ui/client/contracts.generated";
import { useAgentName, useBudgetSettings, useContextSettings, useMailAgent, useRunMailAgent, useSaveBudgetSettings, useSaveContextSettings, useSaveMailAgent } from "@/ui/client/work";
import { useState } from "react";
import { SessionGeneration } from "@/ui/features/agent/SessionGeneration";
import { Button } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { Input } from "@/ui/primitives/Input";
import { Switch } from "@/ui/primitives/Switch";
import { Select } from "@/ui/primitives/Select";
import { SettingRow } from "@/ui/primitives/SettingRow";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";

type Mode = NonNullable<MailAgentSettings["mode"]>;

/** Repeated grouped learning after onboarding, imports and larger downloads. */
function LearnEmails() {
  const settings = useMailAgent();
  const save = useSaveMailAgent();
  const state = settings.data?.learning_state;
  return <SettingRow label={t("agentRuns.mail.learn")} wide>
    <div className="flex flex-col gap-1">
      <Switch label={t("agentRuns.mail.learn")} checked={(settings.data?.learn_emails ?? 0) > 0} onChange={(enabled) => save.mutate({ mode: settings.data?.mode ?? "both", learn_emails: enabled ? 400 : 0 })} />
      <p className="text-sm text-ink-muted">{t("agentRuns.mail.learn.hint")}</p>
      {state === "reading" ? <p role="status" className="text-sm tabular-nums text-ink-secondary">{t("agentRuns.mail.learn.state.reading", { done: settings.data?.learning_done ?? 0, total: settings.data?.learning_total ?? 0 })}</p> : null}
      {state === "done" ? <p className="text-sm text-ink-secondary">{t("agentRuns.mail.learn.state.done")}</p> : null}
    </div>
  </SettingRow>;
}

export function MailAgentCard() {
  const toast = useToast();
  const settings = useMailAgent();
  const save = useSaveMailAgent();
  const run = useRunMailAgent();
  const mailAgent = useAgentName()("mail");
  const options = [
    { value: "each", label: t("agentRuns.mail.each") },
    { value: "hourly", label: t("agentRuns.mail.hourly") },
    { value: "both", label: t("agentRuns.mail.both") },
  ];
  return (
    <Card title={t("agentRuns.mail.title", { agent: mailAgent })} description={t("agentRuns.mail.description")}>
      <SettingRow label={t("agentRuns.mail.when")} wide>
        {settings.data ? <Select label={t("agentRuns.mail.when")} value={settings.data.mode ?? "both"} options={options} onChange={(mode) => save.mutate({ mode: mode as Mode })} /> : <Skeleton className="h-6 w-full" />}
      </SettingRow>
      <LearnEmails />
      <SessionGeneration session="mail-agent" />
      <div className="mt-3">
        <Button
          loading={run.isPending}
          onClick={() =>
            run.mutate(undefined, {
              onSuccess: (result) => toast({ title: t(result.outcome === "started" ? "agentRuns.mail.started" : "agentRuns.mail.nothing", { agent: mailAgent }) }),
              onError: (error) => toast({ title: error instanceof ApiRequestError ? error.detail.message : t("agentRuns.mail.nothing") }),
            })
          }
        >
          {t("agentRuns.mail.run")}
        </Button>
      </div>
    </Card>
  );
}

function ProfileRows({ label, profile, onChange }: { label: string; profile: ContextProfile; onChange: (changes: Partial<ContextProfile>) => void }) {
  const options = [
    { value: "trim", label: t("context.mode.trim") },
    { value: "auto_compact", label: t("context.mode.auto_compact") },
  ];
  return (
    <>
      <SettingRow label={label} wide>
        <Select label={label} value={profile.mode ?? "trim"} options={options} onChange={(mode) => onChange({ mode: mode as NonNullable<ContextProfile["mode"]> })} />
      </SettingRow>
      {profile.mode !== "auto_compact" ? (
        <SettingRow label={t("context.keep")} description={t("context.keep.hint")}>
          <Input className="py-1" aria-label={`${label}: ${t("context.keep")}`} type="number" min={0} value={profile.keep_messages ?? 0} onChange={(event) => onChange({ keep_messages: Number(event.target.value) })} />
        </SettingRow>
      ) : null}
    </>
  );
}

export function ContextCard() {
  const settings = useContextSettings();
  const save = useSaveContextSettings();
  if (!settings.data) return <Card title={t("context.title")}><Skeleton className="h-6 w-full" /></Card>;
  const value: ContextSettings = settings.data;
  return (
    <Card title={t("context.title")} description={t("context.description")}>
      <div data-testid="context-settings">
        <ProfileRows label={t("context.chat")} profile={value.chat} onChange={(changes) => save.mutate({ ...value, chat: { ...value.chat, ...changes } })} />
        <ProfileRows label={t("context.triggered")} profile={value.triggered} onChange={(changes) => save.mutate({ ...value, triggered: { ...value.triggered, ...changes } })} />
      </div>
    </Card>
  );
}

/** A number of tokens, saved when the field is left. Empty is allowed where none means no cap. */
function TokensField({ label, value, optional = false, onSave }: { label: string; value: number | null | undefined; optional?: boolean; onSave: (value: number | null) => void }) {
  const [text, setText] = useState(value ? String(value) : "");
  const commit = () => {
    const trimmed = text.trim();
    if (!trimmed) {
      if (optional && value) onSave(null);
      else setText(value ? String(value) : "");
      return;
    }
    const next = Number(trimmed);
    if (Number.isFinite(next) && next !== value) onSave(Math.round(next));
  };
  return <Input className="py-1" aria-label={label} type="number" min={0} step={10000} value={text} placeholder={optional ? t("budgets.none") : undefined} onChange={(event) => setText(event.target.value)} onBlur={commit} />;
}

/** The usual budgets: what work gets when whoever gives it names none. */
export function BudgetCard() {
  const settings = useBudgetSettings();
  const save = useSaveBudgetSettings();
  const toast = useToast();
  if (!settings.data) return <Card title={t("budgets.title")}><Skeleton className="h-6 w-full" /></Card>;
  const value: BudgetSettings = settings.data;
  const update = (changes: Partial<BudgetSettings>) =>
    save.mutate({ ...value, ...changes }, { onError: (error) => toast({ title: error instanceof ApiRequestError ? error.detail.message : t("budgets.failed") }) });
  return (
    <Card title={t("budgets.title")} description={t("budgets.description")}>
      <div data-testid="budget-settings">
        <SettingRow label={t("budgets.task")} description={t("budgets.task.hint")}>
          <TokensField key={`task-${value.task_tokens}`} label={t("budgets.task")} value={value.task_tokens} onSave={(next) => next && update({ task_tokens: next })} />
        </SettingRow>
        <SettingRow label={t("budgets.long")} description={t("budgets.long.hint")}>
          <TokensField key={`long-${value.long_task_tokens}`} label={t("budgets.long")} value={value.long_task_tokens} onSave={(next) => next && update({ long_task_tokens: next })} />
        </SettingRow>
        <SettingRow label={t("budgets.daily")} description={t("budgets.daily.hint")}>
          <TokensField key={`daily-${value.long_task_daily_tokens ?? "none"}`} label={t("budgets.daily")} value={value.long_task_daily_tokens} optional onSave={(next) => update({ long_task_daily_tokens: next })} />
        </SettingRow>
      </div>
    </Card>
  );
}

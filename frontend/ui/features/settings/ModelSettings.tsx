"use client";

import { copyText } from "@/ui/client/browser";
import { useEffect, useState } from "react";
import { ApiRequestError } from "@/ui/client/api";
import { useQueryClient } from "@tanstack/react-query";
import { useLeadName } from "@/ui/client/home";
import type { ProviderList, ProviderRow } from "@/ui/client/contracts.generated";
import { useAvailableModels, useCancelLogin, useCheckModel, useCliCancel, useCliCode, useCliSignIn, useCliTerminal, useDisconnect, useModelStatus, useProviders, useSaveDefaultModel, useSelectModel, useSetAgentModel, useStartLogin, useTestModel } from "@/ui/client/models";
import { useAgentCards, useListProviderModels, useModelProvider, useSaveModelProvider } from "@/ui/client/work";
import { Button } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { Dialog } from "@/ui/primitives/Dialog";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Field } from "@/ui/primitives/Field";
import { Input, Textarea } from "@/ui/primitives/Input";
import { Select } from "@/ui/primitives/Select";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { Switch } from "@/ui/primitives/Switch";
import { TextLink } from "@/ui/primitives/TextLink";
import { useToast } from "@/ui/primitives/Toast";
import { t, type StringKey } from "@/ui/strings";

const messageOf = (error: unknown) => (error instanceof ApiRequestError ? error.detail.message : t("settings.models.error"));

function SignIn({ code, url }: { code: string; url: string }) {
  const toast = useToast();
  const cancel = useCancelLogin();
  const copy = () => void copyText(code).then(() => toast({ title: t("settings.models.copied") }));
  return (
    <div className="flex flex-col items-start gap-3">
      <p className="text-md text-ink-secondary">{t("settings.models.signIn.steps")}</p>
      <p data-testid="user-code" className="rounded-md bg-surface-sunken px-4 py-2 font-mono text-xl tabular-nums text-ink-primary">
        {code}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <TextLink href={url} target="_blank" rel="noreferrer">
          {t("settings.models.signIn.open")}
        </TextLink>
        <Button onClick={copy}>{t("settings.models.signIn.copy")}</Button>
        <Button variant="quiet" loading={cancel.isPending} onClick={() => cancel.mutate(undefined)}>
          {t("settings.models.signIn.cancel")}
        </Button>
      </div>
      <p role="status" className="flex items-center gap-2 text-md text-ink-muted">
        <StatusDot tone="waiting" />
        {t("settings.models.signIn.waiting")}
      </p>
    </div>
  );
}

function Connected({ email, plan, selected, managed = false }: { email: string | null | undefined; plan: string | null | undefined; selected: string | null | undefined; managed?: boolean }) {
  const models = useAvailableModels(true);
  const select = useSelectModel();
  const disconnect = useDisconnect();
  const test = useTestModel();
  const [prompt, setPrompt] = useState(t("settings.models.test.default"));
  const options = (models.data?.models ?? []).map((model) => ({ value: model.id, label: model.name }));
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="flex min-w-0 items-center gap-2 text-md text-ink-secondary">
          <StatusDot tone="done" />
          <span className="truncate">{email ?? t("settings.models.connected")}</span>
          {plan ? <span className="text-sm text-ink-muted">{plan}</span> : null}
        </p>
        {managed ? null : (
          <Button variant="quiet" loading={disconnect.isPending} onClick={() => disconnect.mutate(undefined)}>
            {t("settings.models.disconnect")}
          </Button>
        )}
      </div>
      {models.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {models.isError ? <ErrorState title={t("settings.models.list.error")} description={messageOf(models.error)} onRetry={() => void models.refetch()} /> : null}
      {models.isSuccess && options.length === 0 ? <p className="text-md text-ink-muted">{t("settings.models.list.empty")}</p> : null}
      {options.length > 0 ? (
        <Field label={t("settings.models.choose")} {...(select.isError ? { error: messageOf(select.error) } : {})}>
          {({ id, invalid, "aria-describedby": describedBy }) => <Select id={id} invalid={invalid} {...(describedBy ? { describedBy } : {})} {...(selected ? { value: selected } : {})} placeholder={t("settings.models.choose.placeholder")} options={options} onChange={(model) => select.mutate(model)} />}
        </Field>
      ) : null}
      {selected ? (
        <form
          className="flex flex-col items-start gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            test.mutate(prompt);
          }}
        >
          <div className="w-full">
            <Field label={t("settings.models.test.label")} hint={t("settings.models.test.hint")}>
              {({ invalid, ...control }) => <Textarea invalid={invalid} rows={2} maxLength={4000} value={prompt} onChange={(event) => setPrompt(event.target.value)} {...control} />}
            </Field>
          </div>
          <Button type="submit" loading={test.isPending} disabled={!prompt.trim()}>
            {t("settings.models.test.send")}
          </Button>
          {test.isError ? <ErrorState title={t("settings.models.test.error")} description={messageOf(test.error)} /> : null}
          {test.isSuccess ? (
            <div data-testid="model-reply" className="w-full whitespace-pre-wrap rounded-md bg-surface-sunken p-3 text-md text-ink-primary">
              {test.data.text}
            </div>
          ) : null}
        </form>
      ) : null}
    </div>
  );
}

function InternalServer() {
  const provider = useModelProvider();
  const save = useSaveModelProvider();
  const list = useListProviderModels();
  const [baseUrl, setBaseUrl] = useState<string | null>(null);
  const [apiKey, setApiKey] = useState("");
  const [tools, setTools] = useState<boolean | null>(null);
  const data = provider.data;
  if (!data) return <Skeleton className="h-6 w-full" />;
  const url = baseUrl ?? data.base_url ?? "";
  const supports = tools ?? data.supports_tools ?? false;
  const options = (list.data?.models ?? []).map((model) => ({ value: model.id, label: model.name }));
  const store = (model: string | null) => save.mutate({ provider: "litellm", base_url: url, model, supports_tools: supports, ...(apiKey ? { api_key: apiKey } : {}) });
  return (
    <div className="flex flex-col gap-3">
      <Field label={t("settings.models.internal.url")} hint={t("settings.models.internal.urlHint")}>{({ invalid, ...control }) => <Input invalid={invalid} spellCheck={false} value={url} onChange={(event) => setBaseUrl(event.target.value)} {...control} />}</Field>
      <Field label={t("settings.models.internal.key")} {...(data.has_key ? { hint: t("settings.models.internal.keySaved") } : {})}>{({ invalid, ...control }) => <Input type="password" autoComplete="off" invalid={invalid} value={apiKey} onChange={(event) => setApiKey(event.target.value)} {...control} />}</Field>
      <Switch label={t("settings.models.internal.tools")} checked={supports} onChange={setTools} />
      {list.isError ? <ErrorState title={t("settings.models.list.error")} description={messageOf(list.error)} /> : null}
      {save.isError ? <ErrorState title={t("settings.models.error")} description={messageOf(save.error)} /> : null}
      <div><Button loading={list.isPending} disabled={!url} onClick={() => list.mutate({ base_url: url, ...(apiKey ? { api_key: apiKey } : {}) }, { onSuccess: result => { const first = result.models[0]; if (first && !result.models.some(item => item.id === data.model)) store(first.id); } })}>{t("settings.models.internal.load")}</Button></div>
      {options.length ? <Field label={t("settings.models.choose")}>{({ invalid, id }) => <Select id={id} invalid={invalid} {...(data.model ? { value: data.model } : {})} placeholder={t("settings.models.choose.placeholder")} options={options} onChange={(model) => store(model)} />}</Field> : null}
      {data.provider === "litellm" && data.model ? <p className="text-md text-ink-secondary">{t("settings.models.internal.using", { model: data.model })}</p> : null}
    </div>
  );
}

type Row = ProviderRow;

const PROVIDER_LABEL: Record<Row["id"], StringKey> = {
  chatgpt: "settings.models.provider.chatgpt",
  "claude-cli": "settings.models.provider.claude",
  "gemini-cli": "settings.models.provider.gemini",
  litellm: "settings.models.provider.internal",
};
const ROW_ORDER = 0;

/** "claude-cli/opus" → its provider and the plain model; "gemini-cli" alone is the CLI's default. */
function split(ref: string): { provider: Row["id"]; model: string | null } {
  const [head, ...rest] = ref.split("/");
  return { provider: head as Row["id"], model: rest.length ? rest.join("/") : null };
}

/** What a provider's row says about it: signed in as whom, or what to do. */
function stateLine(row: Row): string {
  if (row.id === "chatgpt") return row.state === "ready" ? t("settings.models.state.chatgpt", { who: row.detail ?? t("settings.models.connected") }) : t("settings.models.state.chatgpt.out");
  if (row.id === "claude-cli") return { ready: t("settings.models.state.claude", { plan: row.detail ? ` · ${row.detail}` : "" }), signed_out: t("settings.models.state.claude.out"), missing: t("settings.models.state.claude.missing") }[row.state as "ready" | "signed_out" | "missing"] ?? "";
  if (row.id === "gemini-cli") return row.state === "ready" ? t("settings.models.state.gemini.ready", { version: row.detail ?? "" }) : row.state === "installed" ? t("settings.models.state.gemini", { version: row.detail ?? "" }) : t("settings.models.state.gemini.missing");
  return row.state === "ready" ? t("settings.models.state.internal", { where: row.detail ?? "" }) : t("settings.models.state.internal.out");
}

const usable = (row: Row) => row.state === "ready" || row.state === "installed";

/** A CLI's own sign-in, started here: the browser opens on the company's sign-in page; the link
 *  is here too in case it didn't. Claude Code may ask for a code from that page instead. */
function CliSigning({ provider, signing }: { provider: "claude-cli" | "gemini-cli"; signing: NonNullable<Row["sign_in"]> }) {
  const cancel = useCliCancel();
  const send = useCliCode();
  const terminal = useCliTerminal();
  const [code, setCode] = useState("");
  if (signing.state === "failed") {
    return (
      <div data-testid="cli-sign-in" className="flex flex-col items-start gap-2">
        <ErrorState title={t("settings.models.signIn.cliFailed")} {...(signing.error ? { description: signing.error } : {})} />
        <Button variant="quiet" loading={terminal.isPending} onClick={() => terminal.mutate(provider)}>{t("settings.models.openTerminal")}</Button>
        {terminal.isError ? <p role="alert" className="text-sm text-status-danger">{messageOf(terminal.error)}</p> : null}
      </div>
    );
  }
  return (
    <div data-testid="cli-sign-in" className="flex flex-col items-start gap-3 rounded-md bg-surface-sunken p-3">
      <p role="status" className="flex items-center gap-2 text-md text-ink-secondary">
        <StatusDot tone="waiting" />
        {t("settings.models.signIn.browser")}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        {signing.url ? <TextLink href={signing.url} target="_blank" rel="noreferrer">{t("settings.models.signIn.open")}</TextLink> : null}
        <Button variant="quiet" loading={cancel.isPending} onClick={() => cancel.mutate(provider)}>{t("settings.models.signIn.cancel")}</Button>
      </div>
      {provider === "claude-cli" ? (
        <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => { event.preventDefault(); send.mutate({ provider, code }, { onSuccess: () => setCode("") }); }}>
          <div className="w-field-wide"><Field label={t("settings.models.signIn.code")} hint={t("settings.models.signIn.codeHint")}>{({ invalid, ...control }) => <Input invalid={invalid} autoComplete="off" spellCheck={false} value={code} onChange={(event) => setCode(event.target.value)} {...control} />}</Field></div>
          <Button type="submit" loading={send.isPending} disabled={!code.trim()}>{t("settings.models.signIn.send")}</Button>
        </form>
      ) : null}
      {send.isError ? <p role="alert" className="text-sm text-status-danger">{messageOf(send.error)}</p> : null}
    </div>
  );
}

function ProviderLine({ row, isDefault, onDefault, busy }: { row: Row; isDefault: boolean; onDefault: () => void; busy: boolean }) {
  const status = useModelStatus();
  const start = useStartLogin();
  const disconnect = useDisconnect();
  const signIn = useCliSignIn();
  const client = useQueryClient();
  const cli = row.id === "claude-cli" || row.id === "gemini-cli" ? row.id : null;
  const signing = row.sign_in;
  const [help, setHelp] = useState(false);
  const [server, setServer] = useState(false);
  const login = status.data?.login;
  // Sign-in finishing changes this list too, so it is asked again.
  useEffect(() => { void client.invalidateQueries({ queryKey: ["models", "providers"] }); }, [client, status.data?.connected]);
  const recheck = () => void client.invalidateQueries({ queryKey: ["models", "providers"] });
  const how = row.id === "claude-cli" ? "settings.models.how.claude" : row.id === "gemini-cli" ? "settings.models.how.gemini" : null;
  return (
    <li data-testid={`provider-${row.id}`} className="flex flex-col gap-2 border-t border-line-subtle py-3 first:border-t-0">
      <div className="flex flex-wrap items-center gap-3">
        <span className="w-field-narrow shrink-0 text-md font-medium text-ink-primary">{t(PROVIDER_LABEL[row.id])}</span>
        <span className="flex min-w-0 flex-1 items-center gap-2 text-md text-ink-secondary">
          <StatusDot tone={row.state === "ready" ? "done" : row.state === "installed" ? "waiting" : "idle"} />
          <span className="truncate">{stateLine(row)}</span>
        </span>
        <span className="flex shrink-0 items-center gap-1">
          {row.id === "chatgpt" && row.state !== "ready" ? <Button variant="primary" loading={start.isPending} onClick={() => start.mutate(undefined)}>{t("settings.models.connect")}</Button> : null}
          {row.id === "chatgpt" && row.state === "ready" ? <Button variant="quiet" loading={disconnect.isPending} onClick={() => disconnect.mutate(undefined, { onSuccess: recheck })}>{t("settings.models.disconnect")}</Button> : null}
          {row.id === "claude-cli" && row.state === "signed_out" ? <Button variant="quiet" onClick={recheck}>{t("settings.models.checkAgain")}</Button> : null}
          {cli && (row.state === "signed_out" || row.state === "installed") && signing?.state !== "waiting" ? <Button variant="primary" loading={signIn.isPending} onClick={() => signIn.mutate(cli)}>{t("settings.models.signIn")}</Button> : null}
          {how && !usable(row) ? <Button variant="quiet" aria-expanded={help} onClick={() => setHelp(!help)}>{t("settings.models.howTo")}</Button> : null}
          {row.id === "litellm" ? <Button variant="quiet" onClick={() => setServer(true)}>{t(row.state === "ready" ? "settings.models.change" : "settings.models.setUp")}</Button> : null}
          {usable(row) ? (isDefault ? <span data-testid="provider-default" className="rounded-md bg-accent-fill px-2 py-1 text-sm font-medium text-accent-fillOn">{t("settings.models.default")}</span> : <Button loading={busy} onClick={onDefault}>{t("settings.models.makeDefault")}</Button>) : null}
        </span>
      </div>
      {help && how ? <p className="pl-1 text-sm text-ink-secondary">{t(how)}</p> : null}
      {row.id === "chatgpt" && row.state !== "ready" && login?.state === "waiting" && login.user_code && login.verification_url ? <SignIn code={login.user_code} url={login.verification_url} /> : null}
      {row.id === "chatgpt" && (start.isError || login?.state === "failed") ? <ErrorState title={t("settings.models.signIn.failed")} {...(start.isError ? { description: messageOf(start.error) } : login?.error ? { description: login.error } : {})} /> : null}
      {cli && signing && signing.state !== "done" ? <CliSigning provider={cli} signing={signing} /> : null}
      {signIn.isError ? <ErrorState title={t("settings.models.signIn.cliFailed")} description={messageOf(signIn.error)} /> : null}
      {row.id === "litellm" ? <Dialog title={t("settings.models.provider.internal")} open={server} onOpenChange={(open) => { setServer(open); if (!open) recheck(); }}><InternalServer /></Dialog> : null}
    </li>
  );
}

/** Which model the default is, and which each agent uses, from the providers that can be used. */
function WhoUsesWhat({ list }: { list: ProviderList }) {
  const cards = useAgentCards();
  const setModel = useSetAgentModel();
  const saveDefault = useSaveDefaultModel();
  const test = useCheckModel();
  const [prompt, setPrompt] = useState(t("settings.models.test.default"));
  const options = list.providers.filter(usable).flatMap((row) => (row.models ?? []).map((model) => ({ value: model.id, label: `${t(PROVIDER_LABEL[row.id])} · ${model.name}` })));
  const agents = (cards.data?.cards ?? []).filter((card) => card.kind !== "yours");
  const DEFAULT = "default";
  const withChoice = (value: string | null | undefined) => (value && !options.some((option) => option.value === value) ? [{ value, label: t("settings.models.fromFile", { model: value }) }] : []);
  return (
    <Card title={t("settings.models.who.title")} description={t("settings.models.who.description")}>
      <ul className="flex flex-col">
        <li className="flex items-center gap-3 py-2">
          <span className="w-field shrink-0 text-md text-ink-primary">{t("settings.models.default")}</span>
          <div className="min-w-0 flex-1">
            <Select label={t("settings.models.choose")} compact {...(list.default_model ? { value: list.default_model } : {})} placeholder={t("settings.models.choose.placeholder")} options={[...options, ...withChoice(list.default_model)]} onChange={(value) => saveDefault.mutate(split(value))} />
          </div>
        </li>
        {agents.map((card) => (
          <li key={card.id} data-testid="agent-model" className="flex items-center gap-3 border-t border-line-subtle py-2">
            <span className="w-field shrink-0 truncate text-md text-ink-primary">{card.name}</span>
            <div className="min-w-0 flex-1">
              <Select label={t("settings.models.forAgent", { agent: card.name })} compact value={card.model ?? DEFAULT} options={[{ value: DEFAULT, label: t("settings.models.useDefault") }, ...options, ...withChoice(card.model)]} onChange={(value) => setModel.mutate({ id: card.id, model: value === DEFAULT ? null : value })} />
            </div>
          </li>
        ))}
      </ul>
      {saveDefault.isError || setModel.isError ? <ErrorState title={t("settings.models.error")} description={messageOf(saveDefault.error ?? setModel.error)} /> : null}
      {list.default_model ? (
        <form className="mt-4 flex flex-col items-start gap-3 border-t border-line-subtle pt-4" onSubmit={(event) => { event.preventDefault(); test.mutate({ prompt }); }}>
          <div className="w-full">
            <Field label={t("settings.models.test.label")} hint={t("settings.models.test.hint")}>
              {({ invalid, ...control }) => <Textarea invalid={invalid} rows={2} maxLength={4000} value={prompt} onChange={(event) => setPrompt(event.target.value)} {...control} />}
            </Field>
          </div>
          <Button type="submit" loading={test.isPending} disabled={!prompt.trim()}>{t("settings.models.test.send")}</Button>
          {test.isError ? <ErrorState title={t("settings.models.test.error")} description={messageOf(test.error)} /> : null}
          {test.isSuccess ? <div data-testid="model-reply" className="w-full whitespace-pre-wrap rounded-md bg-surface-sunken p-3 text-md text-ink-primary">{test.data.text}</div> : null}
        </form>
      ) : null}
    </Card>
  );
}

/** Settings › Models (2026-12-05, design A): every provider in one list, then which model the
 *  default and each agent use. ChatGPT signs in here; Claude Code and Gemini CLI are signed in
 *  to in a terminal, and NexusAI runs them with their own tools off (TODO 29). */
export function ModelSettings() {
  const status = useModelStatus();
  const providers = useProviders();
  const saveDefault = useSaveDefaultModel();
  const lead = useLeadName();
  if (status.data?.managed) {
    return (
      <Card title={t("settings.models.title")} description={t("settings.models.description.system")}>
        <Connected email={null} plan={null} selected={status.data.selected_model} managed />
      </Card>
    );
  }
  const list = providers.data;
  const makeDefault = (row: Row) => {
    const current = list?.default_model ? split(list.default_model) : null;
    const first = (row.models ?? [])[ROW_ORDER];
    // ChatGPT keeps the model already chosen for it; the CLIs start on their first (their best).
    const model = row.id === "chatgpt" && status.data?.selected_model ? status.data.selected_model : first ? split(first.id).model : null;
    saveDefault.mutate({ provider: row.id, model: current?.provider === row.id ? current.model : model });
  };
  return (
    <div className="flex flex-col gap-4">
      <Card title={t("settings.models.title")} description={t("settings.models.description", { agent: lead })}>
        {providers.isPending ? <Skeleton className="h-6 w-full" /> : null}
        {providers.isError ? <ErrorState title={t("settings.models.status.error")} description={messageOf(providers.error)} onRetry={() => void providers.refetch()} /> : null}
        {list ? (
          <ul aria-label={t("settings.models.title")} className="flex flex-col">
            {list.providers.map((row) => <ProviderLine key={row.id} row={row} isDefault={list.default_provider === row.id} busy={saveDefault.isPending && saveDefault.variables?.provider === row.id} onDefault={() => makeDefault(row)} />)}
          </ul>
        ) : null}
      </Card>
      {list ? <WhoUsesWhat list={list} /> : null}
    </div>
  );
}

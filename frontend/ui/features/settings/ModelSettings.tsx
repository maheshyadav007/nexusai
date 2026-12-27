"use client";

import { modelForDefault } from "./modelDefault";
import { copyText } from "@/ui/client/browser";
import { useEffect, useState } from "react";
import { ApiRequestError } from "@/ui/client/api";
import { useQueryClient } from "@tanstack/react-query";
import { useLeadName } from "@/ui/client/home";
import type { ProviderList, ProviderRow } from "@/ui/client/contracts.generated";
import { useCancelLogin, useCheckModel, useCliCancel, useCliCode, useCliSignIn, useCliSignOut, useCliTerminal, useDisconnect, useModelStatus, useProviders, useSaveDefaultModel, useSetAgentModel, useStartLogin } from "@/ui/client/models";
import { useAgentCards, useListProviderModels, useModelProvider, useSaveModelProvider } from "@/ui/client/work";
import { Button } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { Dialog } from "@/ui/primitives/Dialog";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Field } from "@/ui/primitives/Field";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input, Textarea } from "@/ui/primitives/Input";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/Menu";
import { Segmented } from "@/ui/primitives/Segmented";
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
  gemini: "settings.models.provider.gemini",
  litellm: "settings.models.provider.internal",
};

/** "claude-cli/opus" → its provider and the plain model; "gemini" alone is its default. */
function split(ref: string): { provider: Row["id"]; model: string | null } {
  const [head, ...rest] = ref.split("/");
  return { provider: head as Row["id"], model: rest.length ? rest.join("/") : null };
}

/** What a provider's row says about it: signed in as whom, or what to do. */
function stateLine(row: Row, managed: boolean): string {
  if (row.id === "chatgpt") return row.state === "ready" ? t("settings.models.state.chatgpt", { who: row.detail ?? t("settings.models.connected") }) : t("settings.models.state.chatgpt.out");
  if (row.id === "claude-cli") return { ready: t("settings.models.state.claude", { plan: row.detail ? ` · ${row.detail}` : "" }), signed_out: t("settings.models.state.claude.out"), missing: t("settings.models.state.claude.missing") }[row.state as "ready" | "signed_out" | "missing"] ?? "";
  if (row.id === "gemini") return t(row.state === "ready" ? "settings.models.state.gemini.ready" : "settings.models.state.gemini.out");
  if (managed) return t("settings.models.state.company");
  return row.state === "ready" ? t("settings.models.state.internal", { where: row.detail ?? "" }) : t("settings.models.state.internal.out");
}

const usable = (row: Row) => row.state === "ready";

/** A sign-in started here: the browser opens on the company's sign-in page; the link is here too
 *  in case it didn't. Gemini's page always shows a code to paste, Claude Code's only sometimes. */
function CliSigning({ provider, signing }: { provider: "claude-cli" | "gemini"; signing: NonNullable<Row["sign_in"]> }) {
  const direct = provider === "gemini";
  const cancel = useCliCancel();
  const send = useCliCode();
  const terminal = useCliTerminal();
  const [code, setCode] = useState("");
  if (signing.state === "failed") {
    return (
      <div data-testid="cli-sign-in" className="flex flex-col items-start gap-2">
        <ErrorState title={t("settings.models.signIn.cliFailed")} {...(signing.error ? { description: signing.error } : {})} />
        {direct ? null : <Button variant="quiet" loading={terminal.isPending} onClick={() => terminal.mutate(provider)}>{t("settings.models.openTerminal")}</Button>}
        {terminal.isError ? <p role="alert" className="text-sm text-status-danger">{messageOf(terminal.error)}</p> : null}
      </div>
    );
  }
  return (
    <div data-testid="cli-sign-in" className="flex flex-col items-start gap-3 rounded-md bg-surface-sunken p-3">
      <p role="status" className="flex items-center gap-2 text-md text-ink-secondary">
        <StatusDot tone="waiting" />
        {t(direct ? "settings.models.signIn.direct" : "settings.models.signIn.browser")}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        {signing.url ? <TextLink href={signing.url} target="_blank" rel="noreferrer">{t("settings.models.signIn.open")}</TextLink> : null}
        <Button variant="quiet" loading={cancel.isPending} onClick={() => cancel.mutate(provider)}>{t("settings.models.signIn.cancel")}</Button>
      </div>
      {signing.asks_code ? (
        <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => { event.preventDefault(); send.mutate({ provider, code }, { onSuccess: () => setCode("") }); }}>
          <div className="w-field-wide"><Field label={t("settings.models.signIn.code")} hint={t(direct ? "settings.models.signIn.directHint" : "settings.models.signIn.codeHint")}>{({ invalid, ...control }) => <Input invalid={invalid} autoComplete="off" spellCheck={false} value={code} onChange={(event) => setCode(event.target.value)} {...control} />}</Field></div>
          <Button type="submit" loading={send.isPending} disabled={!code.trim()}>{t("settings.models.signIn.send")}</Button>
        </form>
      ) : null}
      {send.isError ? <p role="alert" className="text-sm text-status-danger">{messageOf(send.error)}</p> : null}
    </div>
  );
}

/** One provider: its name and state on top, what it says in full below, one action, and the rare
 *  ones (disconnect, check again, how to set it up, change the server) under ⋯ (2026-12-09). */
function ProviderLine({ row, isDefault, onDefault, busy, managed }: { row: Row; isDefault: boolean; onDefault: () => void; busy: boolean; managed: boolean }) {
  const status = useModelStatus();
  const start = useStartLogin();
  const disconnect = useDisconnect();
  const signIn = useCliSignIn();
  const signOut = useCliSignOut();
  const client = useQueryClient();
  const cli = row.id === "claude-cli" || row.id === "gemini" ? row.id : null;
  const signing = row.sign_in;
  const [help, setHelp] = useState(false);
  const [server, setServer] = useState(false);
  const [testing, setTesting] = useState(false);
  const login = status.data?.login;
  // Sign-in finishing changes this list too, so it is asked again.
  useEffect(() => { void client.invalidateQueries({ queryKey: ["models", "providers"] }); }, [client, status.data?.connected]);
  const recheck = () => void client.invalidateQueries({ queryKey: ["models", "providers"] });
  const how = row.id === "claude-cli" ? "settings.models.how.claude" : row.id === "gemini" ? "settings.models.how.gemini" : null;
  const signsIn = cli && row.state === "signed_out" && signing?.state !== "waiting";
  const action =
    row.id === "chatgpt" && row.state !== "ready" ? <Button variant="primary" loading={start.isPending} onClick={() => start.mutate(undefined)}>{t("settings.models.connect")}</Button>
    : signsIn ? <Button variant="primary" loading={signIn.isPending} onClick={() => signIn.mutate(cli)}>{t("settings.models.signIn")}</Button>
    : row.id === "litellm" && !managed && row.state !== "ready" ? <Button onClick={() => setServer(true)}>{t("settings.models.setUp")}</Button>
    : usable(row) && !isDefault ? <Button loading={busy} onClick={onDefault}>{t("settings.models.makeDefault")}</Button>
    : null;
  const tried = row.models?.[0]?.id;
  const more: MenuItem[] = [
    // ST-2: every signed-in model can be tried, not only the default.
    ...(usable(row) && tried ? [{ id: "test", label: t("settings.models.test.open"), onSelect: () => setTesting(true) }] : []),
    ...(row.id === "litellm" && !managed && row.state === "ready" ? [{ id: "change", label: t("settings.models.change"), onSelect: () => setServer(true) }] : []),
    ...(row.id === "claude-cli" && row.state === "signed_out" ? [{ id: "check", label: t("settings.models.checkAgain"), onSelect: recheck }] : []),
    ...(how && !usable(row) ? [{ id: "how", label: t("settings.models.howTo"), onSelect: () => setHelp(!help) }] : []),
    ...(row.id === "chatgpt" && row.state === "ready" ? [{ id: "disconnect", label: t("settings.models.disconnect"), onSelect: () => disconnect.mutate(undefined, { onSuccess: recheck }) }] : []),
    ...(cli && row.state === "ready" ? [{ id: "sign-out", label: t("settings.models.disconnect"), onSelect: () => signOut.mutate(cli) }] : []),
  ];
  const name = t(PROVIDER_LABEL[row.id]);
  return (
    <li data-testid={`provider-${row.id}`} className="flex flex-col gap-2 border-t border-line-subtle py-4 first:border-t-0 first:pt-1">
      <ContextMenu items={more}>
      <div {...(more.length ? { tabIndex: 0 } : {})} data-testid="provider-line" className={`focus-ring -mx-2 flex items-start gap-3 rounded-md px-2 py-1 transition-colors duration-fast ${more.length ? "hover:bg-hover data-[state=open]:bg-hover" : ""}`}>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="flex items-center gap-2 text-md font-medium text-ink-primary">
            <StatusDot tone={row.state === "ready" ? "done" : "idle"} />
            {name}
            {usable(row) && isDefault ? <span data-testid="provider-default" className="rounded-md bg-selected px-2 py-px text-sm font-normal text-ink-primary">{t("settings.models.default")}</span> : null}
          </span>
          <span className="text-sm text-ink-secondary">{stateLine(row, managed)}</span>
        </div>
        <span className="flex shrink-0 items-center gap-1">
          {action}
        </span>
      </div>
      </ContextMenu>
      {help && how ? <p className="text-sm text-ink-secondary">{t(how)}</p> : null}
      {row.id === "chatgpt" && row.state !== "ready" && login?.state === "waiting" && login.user_code && login.verification_url ? <SignIn code={login.user_code} url={login.verification_url} /> : null}
      {row.id === "chatgpt" && (start.isError || login?.state === "failed") ? <ErrorState title={t("settings.models.signIn.failed")} {...(start.isError ? { description: messageOf(start.error) } : login?.error ? { description: login.error } : {})} /> : null}
      {cli && signing && signing.state !== "done" ? <CliSigning provider={cli} signing={signing} /> : null}
      {signIn.isError ? <ErrorState title={t("settings.models.signIn.cliFailed")} description={messageOf(signIn.error)} /> : null}
      {signOut.isError ? <ErrorState title={t("settings.models.error")} description={messageOf(signOut.error)} /> : null}
      {disconnect.isError ? <ErrorState title={t("settings.models.error")} description={messageOf(disconnect.error)} /> : null}
      {testing && tried ? <TestDialog model={tried} open={testing} onOpenChange={setTesting} /> : null}
      {row.id === "litellm" && !managed ? <Dialog title={t("settings.models.provider.internal")} open={server} onOpenChange={(open) => { setServer(open); if (!open) recheck(); }}><InternalServer /></Dialog> : null}
    </li>
  );
}

const optionsOf = (list: ProviderList) => list.providers.filter(usable).flatMap((row) => (row.models ?? []).map((model) => ({ value: model.id, label: `${t(PROVIDER_LABEL[row.id])} · ${model.name}` })));
const withChoice = (options: { value: string }[], value: string | null | undefined) => (value && !options.some((option) => option.value === value) ? [{ value, label: t("settings.models.fromFile", { model: value }) }] : []);

/** A short message to one provider's model (or the default), in a dialog, to see it answer. */
function TestDialog({ model, open, onOpenChange }: { model?: string; open: boolean; onOpenChange: (open: boolean) => void }) {
  const test = useCheckModel();
  const [prompt, setPrompt] = useState(t("settings.models.test.default"));
  return (
    <Dialog title={t("settings.models.test.label")} open={open} onOpenChange={onOpenChange}>
      <form className="flex flex-col items-start gap-3" onSubmit={(event) => { event.preventDefault(); test.mutate(model ? { prompt, model } : { prompt }); }}>
        <div className="w-full">
          <Field label={t("settings.models.test.label")} hint={t("settings.models.test.hint")}>
            {({ invalid, ...control }) => <Textarea invalid={invalid} rows={2} maxLength={4000} value={prompt} onChange={(event) => setPrompt(event.target.value)} {...control} />}
          </Field>
        </div>
        <Button type="submit" loading={test.isPending} disabled={!prompt.trim()}>{t("settings.models.test.send")}</Button>
        {test.isError ? <ErrorState title={t("settings.models.test.error")} description={messageOf(test.error)} /> : null}
        {test.isSuccess ? <div data-testid="model-reply" className="w-full whitespace-pre-wrap rounded-md bg-surface-sunken p-3 text-md text-ink-primary">{test.data.text}</div> : null}
      </form>
    </Dialog>
  );
}

function TestMessage() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button variant="quiet" onClick={() => setOpen(true)}>{t("settings.models.test.open")}</Button>
      <TestDialog open={open} onOpenChange={setOpen} />
    </>
  );
}

/** The model Posty and every agent on Default use, and how much it thinks. */
function DefaultModel({ list }: { list: ProviderList }) {
  const saveDefault = useSaveDefaultModel();
  const lead = useLeadName();
  const options = optionsOf(list);
  const model = list.providers.flatMap((row) => (row.models ?? []).map((item) => ({ ...item, provider: row }))).find((item) => item.id === list.default_model);
  const efforts = model?.efforts ?? [];
  const effort = model?.provider.default_effort ?? null;
  const save = (ref: string, level: string | null) => saveDefault.mutate({ ...split(ref), effort: level });
  return (
    <Card title={t("settings.models.default")} description={t("settings.models.default.description", { agent: lead })}>
      <div className="flex flex-col gap-4">
        <div className="w-field-wide">
          <Field label={t("settings.models.default.model")}>{({ invalid, id }) => <Select id={id} invalid={invalid} {...(list.default_model ? { value: list.default_model } : {})} placeholder={t("settings.models.choose.placeholder")} options={[...options, ...withChoice(options, list.default_model)]} onChange={(value) => save(value, null)} />}</Field>
        </div>
        {efforts.length && list.default_model ? (
          <div data-testid="default-effort" className="flex flex-col gap-2">
            <Segmented label={t("chat.effort")} value={effort && efforts.includes(effort) ? effort : undefined} options={efforts.map((level) => ({ value: level, label: (t(`chat.effort.${level}` as StringKey) as string | undefined) ?? level }))} onChange={(level) => save(list.default_model ?? "", level)} />
            <p className="text-sm text-ink-muted">{t("settings.models.default.effortHint")}</p>
          </div>
        ) : null}
        {saveDefault.isError ? <ErrorState title={t("settings.models.error")} description={messageOf(saveDefault.error)} /> : null}
        {list.default_model ? <div><TestMessage /></div> : null}
      </div>
    </Card>
  );
}

/** Which model each agent uses, from the providers that can be used: Default unless set. */
function AgentModels({ list }: { list: ProviderList }) {
  const cards = useAgentCards();
  const setModel = useSetAgentModel();
  const options = optionsOf(list);
  const agents = (cards.data?.cards ?? []).filter((card) => card.kind !== "yours");
  const DEFAULT = "default";
  return (
    <Card title={t("settings.models.who.title")} description={t("settings.models.who.description")}>
      <ul className="flex flex-col">
        {agents.map((card) => (
          <li key={card.id} data-testid="agent-model" className="flex items-center justify-between gap-3 border-t border-line-subtle py-2 first:border-t-0">
            <span className="min-w-0 truncate text-md text-ink-primary">{card.name}</span>
            <Select quiet label={t("settings.models.forAgent", { agent: card.name })} value={card.model ?? DEFAULT} options={[{ value: DEFAULT, label: t("settings.models.useDefault") }, ...options, ...withChoice(options, card.model)]} onChange={(value) => setModel.mutate({ id: card.id, model: value === DEFAULT ? null : value })} />
          </li>
        ))}
      </ul>
      {setModel.isError ? <ErrorState title={t("settings.models.error")} description={messageOf(setModel.error)} /> : null}
    </Card>
  );
}

/** Settings › Models (2026-12-05, design A): every provider in one list, then which model the
 *  default and each agent use. ChatGPT signs in here; Claude Code and Gemini are signed in
 *  to in a terminal, and NexusAI runs them with their own tools off (TODO 29). */
export function ModelSettings() {
  const providers = useProviders();
  const saveDefault = useSaveDefaultModel();
  const lead = useLeadName();
  const list = providers.data;
  const makeDefault = (row: Row) => saveDefault.mutate({ provider: row.id, model: modelForDefault(row.id, row.models ?? [], list?.default_model ?? null), effort: null });
  return (
    <div className="flex flex-col gap-4">
      <Card title={t("settings.models.title")} description={t("settings.models.description", { agent: lead })}>
        {providers.isPending ? <Skeleton className="h-6 w-full" /> : null}
        {providers.isError ? <ErrorState title={t("settings.models.status.error")} description={messageOf(providers.error)} onRetry={() => void providers.refetch()} /> : null}
        {list ? (
          <ul aria-label={t("settings.models.title")} className="flex flex-col">
            {list.providers.map((row) => <ProviderLine key={row.id} row={row} isDefault={list.default_provider === row.id} busy={saveDefault.isPending && saveDefault.variables?.provider === row.id} onDefault={() => makeDefault(row)} managed={list.managed ?? false} />)}
          </ul>
        ) : null}
        {/* A refused change says why, instead of the button seeming to do nothing (2026-12-05). */}
        {saveDefault.isError ? <ErrorState title={t("settings.models.error")} description={messageOf(saveDefault.error)} /> : null}
      </Card>
      {list ? <DefaultModel list={list} /> : null}
      {list ? <AgentModels list={list} /> : null}
    </div>
  );
}

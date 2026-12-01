"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { ApiRequestError } from "@/ui/client/api";
import { useAddConnector, useApproveConnector, useConnectors, useRefreshConnector, useRemoveConnector, useSetConnectorEnabled, useTestConnector } from "@/ui/client/connectors";
import type { AddConnector, Connector, ConnectorTool } from "@/ui/client/contracts.generated";
import { usePermissions, useSavePermissions } from "@/ui/client/sessions";
import { PstImportCard } from "@/ui/features/mail/PstImportCard";
import { AccountSettings } from "@/ui/features/settings/AccountSettings";
import { Icon } from "@/ui/icons";
import { Rise } from "@/ui/primitives/Motion";
import { Pressable } from "@/ui/primitives/Pressable";
import { Button } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { Dialog } from "@/ui/primitives/Dialog";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { ExpandRow } from "@/ui/primitives/ExpandRow";
import { Field } from "@/ui/primitives/Field";
import { Input, Textarea } from "@/ui/primitives/Input";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Segmented } from "@/ui/primitives/Segmented";
import { Select } from "@/ui/primitives/Select";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { Switch } from "@/ui/primitives/Switch";
import { t, tn, type StringKey } from "@/ui/strings";

type Audience = AddConnector["audience"];
type Level = "allow" | "ask" | "off";

const TONES = { ok: "done", failed: "failed", changed: "waiting", off: "idle", starting: "running" } as const;
const STATE_LABEL: Readonly<Record<string, StringKey>> = {
  ok: "connectors.state.ok",
  failed: "connectors.state.failed",
  changed: "connectors.state.changed",
  off: "connectors.state.off",
  starting: "connectors.state.starting",
};
const INSECURE = "http://";

/** The mail account and old mail together. Setup and the Connectors page both show this. */
export function EmailConnector({ brief = false }: { brief?: boolean }) {
  return (
    <div className="flex flex-col gap-4">
      <AccountSettings brief={brief} />
      {brief ? null : <ExpandRow variant="plain" label={t("connections.archives")} title={t("connections.archives")} meta={t("connections.archives.hint")}>
        <PstImportCard />
      </ExpandRow>}
    </div>
  );
}

function ToolRow({ tool }: { tool: ConnectorTool }) {
  const permissions = usePermissions();
  const save = useSavePermissions();
  const options = [
    { value: "ask", label: t("permissions.ask") },
    { value: "allow", label: t("permissions.allow") },
    { value: "off", label: t("permissions.off") },
  ];
  // A server's tools run without asking unless set otherwise (decided 2026-11-26).
  const value = (permissions.data?.tools?.[tool.id] ?? "allow") as Level;
  return (
    <li data-testid="connector-tool" className="flex items-center justify-between gap-4 border-b border-line-subtle py-2 last:border-b-0">
      <span className="flex min-w-0 flex-col">
        <span className="text-md text-ink-primary">{tool.name}</span>
        {tool.description ? <span className="break-words text-sm text-ink-muted">{tool.description}</span> : null}
      </span>
      <div className="w-rail-wide shrink-0">
        <Select label={t("connectors.tool.level", { name: tool.name })} value={value} options={options} onChange={(level) => permissions.data && save.mutate({ ...permissions.data, tools: { ...permissions.data.tools, [tool.id]: level as Level } })} />
      </div>
    </li>
  );
}

export function ServerRow({ connector }: { connector: Connector }) {
  const refresh = useRefreshConnector();
  const approve = useApproveConnector();
  const remove = useRemoveConnector();
  const enable = useSetConnectorEnabled();
  const tools = connector.tools ?? [];
  const state = connector.state;
  return (
    <ExpandRow
      variant="plain"
      label={t("connectors.open", { name: connector.name })}
      testid="connector"
      leading={<StatusDot tone={TONES[state]} />}
      title={connector.name}
      meta={`${t(STATE_LABEL[state] ?? "connectors.state.ok")} · ${tn("connectors.tools", tools.length)} · ${t(connector.audience === "public" ? "connectors.audience.public" : "connectors.audience.internal")}`}
      aside={<Switch label={t("connectors.enabled", { name: connector.name })} hideLabel checked={connector.enabled ?? true} onChange={(enabled) => enable.mutate({ id: connector.id, enabled })} />}
      defaultOpen={state === "changed"}
    >
      <div className="flex flex-col gap-3">
        <p className="break-all text-sm text-ink-muted">{connector.transport === "stdio" ? [connector.command, ...(connector.args ?? [])].join(" ") : connector.transport === "local" ? connector.name : connector.url}</p>
        {connector.detail ? <p data-testid="connector-detail" className="text-md text-ink-secondary">{connector.detail}</p> : null}
        {state === "changed" ? <div><Button variant="primary" loading={approve.isPending} onClick={() => approve.mutate(connector.id)}>{t("connectors.approve")}</Button></div> : null}
        <ul className="flex flex-col">
          {tools.map((tool) => (
            <ToolRow key={tool.id} tool={tool} />
          ))}
        </ul>
        <div className="flex gap-2">
          <Button loading={refresh.isPending} onClick={() => refresh.mutate(connector.id)}>{t("connectors.refresh")}</Button>
          <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate(connector.id)}>{t("connectors.remove")}</Button>
        </div>
      </div>
    </ExpandRow>
  );
}

/** Adding a server. Opened by its own button, or, given open and onOpenChange, by a menu. */
export function AddServer({ open: given, onOpenChange }: { open?: boolean; onOpenChange?: (open: boolean) => void } = {}) {
  const test = useTestConnector();
  const add = useAddConnector();
  const [own, setOwn] = useState(false);
  const open = given ?? own;
  const setOpen = (next: boolean) => (onOpenChange ?? setOwn)(next);
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [token, setToken] = useState("");
  const [audience, setAudience] = useState<Audience>("internal");
  const [transport, setTransport] = useState<"http" | "sse" | "stdio">("http");
  // A program (stdio): what runs, one argument a line, and its variables, kept as secrets.
  const [command, setCommand] = useState("");
  const [args, setArgs] = useState("");
  const [vars, setVars] = useState<{ name: string; value: string }[]>([]);
  const program = transport === "stdio";
  // Headers such as an API key or a tenant id. Values are kept as secrets once added.
  const [headers, setHeaders] = useState<{ name: string; value: string }[]>([]);
  const sent = Object.fromEntries(headers.filter((row) => row.name.trim() && row.value).map((row) => [row.name.trim(), row.value]));
  const env = Object.fromEntries(vars.filter((row) => row.name.trim()).map((row) => [row.name.trim(), row.value]));
  const input = program
    ? { transport, command: command.trim(), args: args.split("\n").map((line) => line.trim()).filter(Boolean), env }
    : { url: url.trim(), transport, headers: sent, ...(token ? { token } : {}) };
  const ready = program ? Boolean(command.trim()) : Boolean(url.trim());
  const setVar = (index: number, change: Partial<{ name: string; value: string }>) => setVars(vars.map((row, at) => (at === index ? { ...row, ...change } : row)));
  const setHeader = (index: number, change: Partial<{ name: string; value: string }>) => setHeaders(headers.map((row, at) => (at === index ? { ...row, ...change } : row)));
  const reset = () => {
    setName("");
    setUrl("");
    setToken("");
    setHeaders([]);
    setTransport("http");
    setCommand("");
    setArgs("");
    setVars([]);
    test.reset();
    add.reset();
  };
  return (
    <Dialog
      title={t("connectors.add")}
      description={t("connectors.add.description")}
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) reset();
      }}
      {...(given === undefined ? { trigger: <Button variant="primary">{t("connectors.add")}</Button> } : {})}
    >
      <form
        className="flex max-h-dialog flex-col gap-3 overflow-y-auto"
        onSubmit={(event) => {
          event.preventDefault();
          add.mutate({ name: name.trim(), audience, ...input }, { onSuccess: () => { setOpen(false); reset(); } });
        }}
      >
        <Field label={t("connectors.name")}>{({ invalid, ...control }) => <Input invalid={invalid} value={name} onChange={(event) => setName(event.target.value)} {...control} />}</Field>
        <Segmented label={t("connectors.transport")} value={transport} options={[{ value: "http", label: t("connectors.transport.http") }, { value: "sse", label: t("connectors.transport.sse") }, { value: "stdio", label: t("connectors.transport.stdio") }]} onChange={(next) => { setTransport(next); test.reset(); }} />
        {program ? (
          <>
            <p className="text-sm text-status-warning">{t("connectors.program.note")}</p>
            <Field label={t("connectors.command")} hint={t("connectors.command.hint")}>{({ invalid, ...control }) => <Input spellCheck={false} placeholder={t("connectors.command.placeholder")} invalid={invalid} value={command} onChange={(event) => setCommand(event.target.value)} {...control} />}</Field>
            <Field label={t("connectors.args")} hint={t("connectors.args.hint")}>{({ invalid, ...control }) => <Textarea spellCheck={false} rows={3} placeholder={t("connectors.args.placeholder")} invalid={invalid} value={args} onChange={(event) => setArgs(event.target.value)} {...control} />}</Field>
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-1 text-sm font-medium text-ink-muted">{t("connectors.vars")}</legend>
              {vars.map((row, index) => (
                <div key={index} className="grid grid-cols-1 gap-2 sm:grid-cols-5">
                  <div className="sm:col-span-2"><Field label={t("connectors.var.name")}>{({ invalid, ...control }) => <Input spellCheck={false} placeholder={t("connectors.var.name.placeholder")} invalid={invalid} value={row.name} onChange={(event) => setVar(index, { name: event.target.value })} {...control} />}</Field></div>
                  <div className="sm:col-span-2"><Field label={t("connectors.header.value")}>{({ invalid, ...control }) => <Input type="password" autoComplete="off" invalid={invalid} value={row.value} onChange={(event) => setVar(index, { value: event.target.value })} {...control} />}</Field></div>
                  <div className="flex items-end"><Button variant="quiet" onClick={() => setVars(vars.filter((_, at) => at !== index))}>{t("connectors.header.remove")}</Button></div>
                </div>
              ))}
              <div><Button variant="quiet" onClick={() => setVars([...vars, { name: "", value: "" }])}>{t("connectors.var.add")}</Button></div>
              <p className="text-sm text-ink-muted">{t("connectors.vars.hint")}</p>
            </fieldset>
          </>
        ) : (
          <>
        <Field label={t("connectors.url")} {...(url.startsWith(INSECURE) ? { hint: t("connectors.url.insecure") } : {})}>{({ invalid, ...control }) => <Input spellCheck={false} placeholder={t("connectors.url.placeholder")} invalid={invalid} value={url} onChange={(event) => setUrl(event.target.value)} {...control} />}</Field>
        <Field label={t("connectors.token")} hint={t("connectors.token.hint")}>{({ invalid, ...control }) => <Input type="password" autoComplete="off" invalid={invalid} value={token} onChange={(event) => setToken(event.target.value)} {...control} />}</Field>
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-sm font-medium text-ink-muted">{t("connectors.headers")}</legend>
          {headers.map((row, index) => (
            <div key={index} className="grid grid-cols-1 gap-2 sm:grid-cols-5">
              <div className="sm:col-span-2"><Field label={t("connectors.header.name")}>{({ invalid, ...control }) => <Input spellCheck={false} placeholder={t("connectors.header.name.placeholder")} invalid={invalid} value={row.name} onChange={(event) => setHeader(index, { name: event.target.value })} {...control} />}</Field></div>
              <div className="sm:col-span-2"><Field label={t("connectors.header.value")}>{({ invalid, ...control }) => <Input type="password" autoComplete="off" invalid={invalid} value={row.value} onChange={(event) => setHeader(index, { value: event.target.value })} {...control} />}</Field></div>
              <div className="flex items-end"><Button variant="quiet" onClick={() => setHeaders(headers.filter((_, at) => at !== index))}>{t("connectors.header.remove")}</Button></div>
            </div>
          ))}
          <div><Button variant="quiet" onClick={() => setHeaders([...headers, { name: "", value: "" }])}>{t("connectors.header.add")}</Button></div>
          <p className="text-sm text-ink-muted">{t("connectors.headers.hint")}</p>
        </fieldset>
          </>
        )}
        <Segmented label={t("connectors.audience")} value={audience} options={[{ value: "internal", label: t("connectors.audience.internal") }, { value: "public", label: t("connectors.audience.public") }]} onChange={setAudience} />
        <p className="text-sm text-ink-muted">{t("connectors.realValues")}</p>
        {test.data && !test.data.ok ? <ErrorState title={t("connectors.test.failed")} description={test.data.error ?? ""} /> : null}
        {test.data?.ok ? (
          <div data-testid="connector-test" className="flex flex-col gap-1 rounded-md bg-surface-sunken p-3">
            <p className="text-md font-medium text-ink-primary">{tn("connectors.tools", test.data.tools?.length ?? 0)}</p>
            <ul className="flex flex-col gap-1">
              {(test.data.tools ?? []).map((tool) => (
                <li key={tool.id} className="text-sm text-ink-secondary">
                  <span className="text-ink-primary">{tool.name}</span> {tool.description}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {add.isError ? <ErrorState title={t("connectors.add.failed")} description={add.error instanceof ApiRequestError ? add.error.detail.message : ""} /> : null}
        <div className="flex flex-wrap gap-2">
          <Button loading={test.isPending} disabled={!ready} onClick={() => test.mutate(input)}>{t("connectors.test")}</Button>
          <Button type="submit" variant="primary" loading={add.isPending} disabled={!name.trim() || !test.data?.ok}>{t("connectors.add.confirm")}</Button>
        </div>
      </form>
    </Dialog>
  );
}

/** The MCP servers list, also the Servers tab on Integrations. */
export function OtherConnectors() {
  const connectors = useConnectors();
  const servers = (connectors.data?.connectors ?? []).filter((row) => row.kind === "mcp");
  return (
    <Card title={t("connectors.mcp")} description={t("connectors.mcp.description")} aside={<AddServer />}>
      {connectors.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {connectors.isError ? <ErrorState title={t("connectors.error")} onRetry={() => void connectors.refetch()} /> : null}
      {connectors.isSuccess && !servers.length ? <EmptyState icon="connectors" title={t("connectors.mcp.empty")} /> : null}
      <div className="flex flex-col gap-2">
        {servers.map((connector) => (
          <ServerRow key={connector.id} connector={connector} />
        ))}
      </div>
    </Card>
  );
}

/** Used on its own page and in Settings, so the two can't drift apart. */
export function ConnectorsContent() {
  const requested = useSearchParams().get("connector");
  const [view, setView] = useState<"overview" | "email" | "mcp">(requested === "email" || requested === "mcp" ? requested : "overview");
  const connectors = useConnectors();
  const all = connectors.data?.connectors ?? [];
  const mail = all.find((item) => item.kind === "email");
  const servers = all.filter((item) => item.kind === "mcp");
  if (view !== "overview") return (
    <Rise key={view} className="flex flex-col gap-4">
      <div className="flex items-center gap-2 text-md">
        <Button variant="quiet" onClick={() => setView("overview")}><Icon name="chevronLeft" className="h-3 w-3" />{t("connections.back")}</Button>
        <span className="text-ink-muted">/</span><h2 className="font-medium text-ink-primary">{t(view === "email" ? "connections.email" : "connections.mcp")}</h2>
      </div>
      {view === "email" ? <EmailConnector /> : <OtherConnectors />}
    </Rise>
  );
  return (
    <Rise className="flex flex-col gap-5">
      <p className="text-md text-ink-secondary">{t("connections.choose")}</p>
      <div className="grid gap-4 md:grid-cols-2">
        <Pressable data-testid="connection-email" onClick={() => setView("email")} className="group flex flex-col items-start gap-4 rounded-lg bg-surface-sunken p-5 text-left transition-colors duration-fast hover:border-line-strong">
          <span className="flex w-full items-center justify-between"><Icon name="inbox" className="h-5 w-5 text-ink-secondary" /><Icon name="chevronRight" className="h-3 w-3 text-ink-muted" /></span>
          <span className="flex flex-col gap-1"><span className="text-lg font-medium text-ink-primary">{t("connections.email")}</span><span className="text-sm text-ink-secondary">{t("connections.email.hint")}</span></span>
          <span className="flex items-center gap-2 text-sm text-ink-muted"><StatusDot tone={mail ? TONES[mail.state] : "idle"} />{mail ? t(STATE_LABEL[mail.state] ?? "connectors.state.off") : t("connections.email.empty")}</span>
        </Pressable>
        <Pressable data-testid="connection-mcp" onClick={() => setView("mcp")} className="group flex flex-col items-start gap-4 rounded-lg bg-surface-sunken p-5 text-left transition-colors duration-fast hover:border-line-strong">
          <span className="flex w-full items-center justify-between"><Icon name="connectors" className="h-5 w-5 text-ink-secondary" /><Icon name="chevronRight" className="h-3 w-3 text-ink-muted" /></span>
          <span className="flex flex-col gap-1"><span className="text-lg font-medium text-ink-primary">{t("connections.mcp")}</span><span className="text-sm text-ink-secondary">{t("connections.mcp.hint")}</span></span>
          <span className="text-sm tabular-nums text-ink-muted">{tn("connections.count", servers.length)}</span>
        </Pressable>
      </div>
      {connectors.isError ? <ErrorState title={t("connectors.error")} onRetry={() => void connectors.refetch()} /> : null}
    </Rise>
  );
}

export function ConnectorsScreen() {
  return (
    <div className="mx-auto flex max-w-reading flex-col gap-5 p-6">
      <PageHeader title={t("nav.connectors")} summary={t("connectors.description")} />
      <ConnectorsContent />
    </div>
  );
}

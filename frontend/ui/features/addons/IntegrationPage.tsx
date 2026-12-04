"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useAddBuiltIn, useBuiltIns, useConnectors, useGitHubAccount, useSetConnectorEnabled } from "@/ui/client/connectors";
import type { InstalledPlugin, PluginAgent, PluginPart } from "@/ui/client/contracts.generated";
import { useBuiltInPlugins, usePluginFile, usePluginFiles, usePlugins, useRemovePlugin, useSetAgentEnabled, useSetPluginEnabled, useSetSkillEnabled, useSkills } from "@/ui/client/work";
import { sentence } from "@/ui/features/addons/AddOnsScreen";
import { GitHubAccountPanel } from "@/ui/features/addons/GitHubAccount";
import { SkillRow } from "@/ui/features/agent/SkillsScreen";
import { LastResult } from "@/ui/features/agent/RoutineParts";
import { ServerRow } from "@/ui/features/connectors/ConnectorsScreen";
import { Icon } from "@/ui/icons";
import { Badge } from "@/ui/primitives/Badge";
import { Button } from "@/ui/primitives/Button";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { Pressable } from "@/ui/primitives/Pressable";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Switch } from "@/ui/primitives/Switch";
import { Tabs } from "@/ui/primitives/Tabs";
import { TextLink } from "@/ui/primitives/TextLink";
import { TextView } from "@/ui/primitives/TextView";
import { t } from "@/ui/strings";

export type IntegrationKind = "plugin" | "connector" | "skill" | "builtin";

function Back() {
  return (
    <TextLink href="/addons" className="inline-flex items-center gap-1 text-sm text-ink-secondary">
      <Icon name="chevronLeft" className="h-4 w-4" />
      {t("nav.addons")}
    </TextLink>
  );
}

const SECTIONS: readonly { kind: PluginPart["kind"]; label: Parameters<typeof t>[0] }[] = [
  { kind: "server", label: "addons.part.servers" },
  { kind: "skill", label: "addons.part.skills" },
  { kind: "agent", label: "addons.part.agents" },
  { kind: "command", label: "addons.part.commands" },
  { kind: "hook", label: "addons.part.hooks" },
  { kind: "other", label: "addons.part.other" },
];
const FIRST_SHOWN = 5;

/** One kind of part: skills with their own switches, the rest listed; what isn't used is greyed,
 *  with why. */
function PartSection({ kind, label, parts, plugin }: { kind: PluginPart["kind"]; label: Parameters<typeof t>[0]; parts: readonly PluginPart[]; plugin: InstalledPlugin }) {
  const skills = useSkills();
  const setSkill = useSetSkillEnabled();
  const [all, setAll] = useState(false);
  if (!parts.length) return null;
  const unused = parts.filter((part) => !part.used);
  const why = unused[0]?.why;
  const shown = all ? parts : parts.slice(0, FIRST_SHOWN);
  const off = new Set((skills.data?.skills ?? []).filter((skill) => skill.off).map((skill) => skill.name));
  return (
    <section aria-label={t(label)} className="flex flex-col">
      <h2 className="flex items-center gap-2 pb-1 text-md font-medium text-ink-primary">
        {t(label)}
        <span className="text-sm font-normal text-ink-muted tabular-nums">{parts.length}</span>
        {unused.length === parts.length ? <Badge tone="warning">{t("addons.notUsed")}</Badge> : null}
      </h2>
      {unused.length === parts.length && why ? <p className="pb-1 text-sm text-ink-muted">{why}</p> : null}
      <ul className="flex flex-col">
        {shown.map((part) => (
          <li key={`${part.kind}-${part.name}`} className={`grid grid-cols-1 items-center gap-x-4 gap-y-1 border-b border-line-subtle py-2 last:border-b-0 md:grid-cols-3 ${part.used ? "" : "opacity-60"}`}>
            <span className="truncate text-md text-ink-primary">{part.name}</span>
            <span className="truncate text-sm text-ink-secondary md:col-span-2 md:flex md:items-center md:justify-between md:gap-3">
              <span className="truncate">{part.description || (part.used ? "" : part.why)}</span>
              {kind === "skill" && part.used ? <Switch label={t("addons.switch", { name: part.name })} hideLabel checked={!off.has(part.name) && plugin.enabled !== false} disabled={plugin.enabled === false} onChange={(enabled) => setSkill.mutate({ name: part.name, enabled })} /> : null}
            </span>
          </li>
        ))}
      </ul>
      {parts.length > FIRST_SHOWN ? <div><Button variant="quiet" onClick={() => setAll(!all)}>{all ? t("addons.showFewer") : t("addons.showAll", { count: parts.length })}</Button></div> : null}
    </section>
  );
}

/** A plugin's agents, each with its own switch; one that can't work yet says why, in a quiet
 *  line. Anything waiting for the person's yes is on the Approvals page, not here (2026-12-02). */
function AgentsSection({ agents, pluginOff = false }: { agents: readonly PluginAgent[]; pluginOff?: boolean }) {
  const setAgent = useSetAgentEnabled();
  if (!agents.length) return null;
  return (
    <section aria-label={t("addons.part.agents")} className="flex flex-col">
      <h2 className="flex items-center gap-2 pb-1 text-md font-medium text-ink-primary">
        {t("addons.part.agents")}
        <span className="text-sm font-normal text-ink-muted tabular-nums">{agents.length}</span>
      </h2>
      <ul className="flex flex-col">
        {agents.map((agent) => (
          <li key={agent.id} data-testid="plugin-agent" className="flex items-center gap-7 border-b border-line-subtle py-2 last:border-b-0">
            <span className="flex min-w-0 flex-1 flex-col">
              <span className="flex items-center gap-2 text-md text-ink-primary">
                <span className="truncate">{agent.name}</span>
                {agent.handle ? <span className="text-sm text-ink-muted">@{agent.handle}</span> : null}
              </span>
              {agent.description ? <span className="truncate text-sm text-ink-secondary">{agent.description}</span> : null}
              {agent.waiting ? <span className="text-sm text-status-warning">{sentence(agent.waiting)}</span> : null}
              {(agent.unknown_tools ?? []).length ? <span className="text-sm text-ink-muted">{t("addons.agent.unknownTools", { names: (agent.unknown_tools ?? []).join(", ") })}</span> : null}
            </span>
            {agent.switchable !== false ? <Switch label={t("addons.switch", { name: agent.name })} hideLabel checked={agent.enabled !== false && !pluginOff} disabled={pluginOff} onChange={(enabled) => setAgent.mutate({ id: agent.id, enabled })} /> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** A built-in plugin's page: what it brings, as for any plugin (Browser, Windows apps, GitHub,
 *  Computer). Not added: Add at the top. No Remove: it comes with the app. */
function BuiltInPage({ name }: { name: string }) {
  const list = useBuiltInPlugins();
  const builtIns = useBuiltIns();
  const addBuiltIn = useAddBuiltIn();
  const setConnector = useSetConnectorEnabled();
  const setAgent = useSetAgentEnabled();
  const skills = useSkills();
  const setSkill = useSetSkillEnabled();
  // GitHub's server starts without gh, so gh is asked first: Connect waits for a sign-in.
  const github = useGitHubAccount(name === "github");
  if (list.isPending || builtIns.isPending) return <Skeleton className="h-40 w-full" />;
  const plugin = (list.data?.plugins ?? []).find((item) => item.name === name);
  if (!plugin) return <EmptyState icon="connectors" title={t("addons.gone")} />;
  const entry = (builtIns.data?.integrations ?? []).find((item) => item.id === plugin.server);
  const added = entry?.connector ?? null;
  const agents = plugin.agents ?? [];
  const skillRows = (skills.data?.skills ?? []).filter((skill) => (plugin.skills ?? []).includes(skill.name));
  const host = (entry?.fields ?? []).find((field) => field.name === "host");
  const isGitHub = plugin.server === "github";
  const ready = !isGitHub || github.data?.state === "signed_in";
  const top = entry && !added
    ? !entry.available ? <span className="text-sm text-ink-muted">{entry.note}</span>
    : !ready ? <span className="text-sm text-ink-muted">{t("addons.github.signInFirst")}</span>
    : <Button variant="primary" loading={addBuiltIn.isPending} onClick={() => addBuiltIn.mutate(entry.id)}>{t("addons.connect")}</Button>
    : added ? <Switch label={t("addons.switch", { name: plugin.display_name })} hideLabel checked={Boolean(added.enabled)} onChange={(enabled) => setConnector.mutate({ id: added.id, enabled })} />
    : agents.length ? <Switch label={t("addons.switch", { name: plugin.display_name })} hideLabel checked={agents.some((agent) => agent.enabled)} onChange={(enabled) => agents.forEach((agent) => setAgent.mutate({ id: agent.id, enabled }))} /> : null;
  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-center gap-4">
        <span aria-hidden className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-surface-sunken font-medium text-xl text-ink-secondary">{plugin.display_name.slice(0, 1).toUpperCase()}</span>
        <div className="flex min-w-0 flex-1 items-center gap-2">
          <h1 className="truncate font-serif text-title text-ink-primary">{plugin.display_name}</h1>
          <Badge>{t("addons.builtIn")}</Badge>
        </div>
        {top}
      </div>
      <div className="grid grid-cols-1 gap-7 md:grid-cols-4">
        <div className="min-w-0 md:col-span-3">
          <Tabs
            label={t("addons.pluginTabs")}
            tabs={[
              {
                value: "overview",
                label: t("addons.overview"),
                content: (
                  <div className="flex flex-col gap-6 pt-4">
                    {plugin.description ? <p className="text-md text-ink-secondary">{plugin.description}</p> : null}
                    {isGitHub ? <GitHubAccountPanel /> : null}
                    {plugin.server ? (
                      <section aria-label={t("addons.part.servers")} className="flex flex-col">
                        <h2 className="flex items-center gap-2 pb-1 text-md font-medium text-ink-primary">{t("addons.part.servers")}<span className="text-sm font-normal text-ink-muted tabular-nums">1</span></h2>
                        {added ? <ul><ServerRow connector={added} /></ul> : <p className="text-sm text-ink-muted">{entry?.name} · {t("addons.server.notAdded")}</p>}
                      </section>
                    ) : null}
                    {skillRows.length ? (
                      <section aria-label={t("addons.part.skills")} className="flex flex-col">
                        <h2 className="flex items-center gap-2 pb-1 text-md font-medium text-ink-primary">{t("addons.part.skills")}<span className="text-sm font-normal text-ink-muted tabular-nums">{skillRows.length}</span></h2>
                        <ul className="flex flex-col">
                          {skillRows.map((skill) => (
                            <li key={skill.name} className="flex items-center gap-7 border-b border-line-subtle py-2 last:border-b-0">
                              <span className="flex min-w-0 flex-1 flex-col"><span className="truncate text-md text-ink-primary">{skill.name}</span><span className="truncate text-sm text-ink-secondary">{skill.description}</span></span>
                              <Switch label={t("addons.switch", { name: skill.name })} hideLabel checked={!skill.off} onChange={(enabled) => setSkill.mutate({ name: skill.name, enabled })} />
                            </li>
                          ))}
                        </ul>
                      </section>
                    ) : null}
                    <AgentsSection agents={agents} />
                  </div>
                ),
              },
              { value: "files", label: t("addons.files"), content: <div className="pt-4"><PluginFiles name={plugin.name} /></div> },
            ]}
          />
        </div>
        <aside className="flex flex-col gap-4 text-sm">
          <div><p className="text-ink-muted">{t("addons.side.madeBy")}</p><p className="text-ink-primary">{plugin.by}</p></div>
          {entry ? <div><p className="text-ink-muted">{t("addons.side.runs")}</p><p className="text-ink-primary">{entry.note}</p></div> : null}
          {host ? <div><p className="text-ink-muted">{t("addons.side.server")}</p><p className="break-all text-ink-primary">{host.value ? (host.from_company ? t("addons.side.fromCompany", { value: host.value }) : host.value) : t("addons.side.githubDefault")}</p></div> : null}
        </aside>
      </div>
    </div>
  );
}

function PluginFiles({ name }: { name: string }) {
  const files = usePluginFiles(name);
  const [open, setOpen] = useState<string | null>(null);
  const file = usePluginFile(name, open);
  if (files.isPending) return <Skeleton className="h-24 w-full" />;
  const paths = files.data?.paths ?? [];
  if (!paths.length) return <EmptyState icon="file" title={t("addons.files.none")} />;
  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
      <ul aria-label={t("addons.files")} className="flex flex-col md:col-span-1">
        {paths.map((path) => (
          <li key={path}>
            <Pressable onClick={() => setOpen(path)} className={`focus-ring w-full truncate rounded-md px-2 py-1 text-left text-sm ${open === path ? "bg-selected text-ink-primary" : "text-ink-secondary hover:bg-hover"}`}>{path}</Pressable>
          </li>
        ))}
      </ul>
      <div className="min-w-0 md:col-span-2">
        {open && file.data ? <TextView title={open} text={file.data.text} className="max-h-modal" /> : <p className="text-sm text-ink-muted">{t("addons.files.pick")}</p>}
      </div>
    </div>
  );
}

function PluginPage({ name }: { name: string }) {
  const router = useRouter();
  const plugins = usePlugins();
  const setPlugin = useSetPluginEnabled();
  const remove = useRemovePlugin();
  if (plugins.isPending) return <Skeleton className="h-40 w-full" />;
  const plugin = (plugins.data?.plugins ?? []).find((item) => item.name === name);
  if (!plugin) return <EmptyState icon="connectors" title={t("addons.gone")} />;
  // Installed before the inventory was kept: what was saved then.
  const parts: PluginPart[] = plugin.parts?.length
    ? plugin.parts
    : [
        ...(plugin.skills ?? []).map((skill) => ({ kind: "skill" as const, name: skill, description: "", used: true, why: "" })),
        ...(plugin.servers ?? []).map((server) => ({ kind: "server" as const, name: server.name, description: server.url || server.command || "", used: true, why: "" })),
        ...(plugin.skipped ?? []).map((what) => ({ kind: "other" as const, name: what, description: "", used: false, why: "" })),
      ];
  const runs = parts.filter((part) => part.kind === "server" && part.used && (part.description ?? "").startsWith(t("addons.runsHere.prefix")));
  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-center gap-4">
        <span aria-hidden className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-surface-sunken font-medium text-xl text-ink-secondary">{(plugin.display_name || plugin.name).slice(0, 1).toUpperCase()}</span>
        <div className="flex min-w-0 flex-1 flex-col">
          <h1 className="truncate font-serif text-title text-ink-primary">{plugin.display_name || plugin.name}</h1>
          <span className="truncate text-sm text-ink-muted">{plugin.source.replace(/^https:\/\/github\.com\//, "")}{plugin.description ? ` · ${plugin.description}` : ""}</span>
        </div>
        <Switch label={t("addons.switch", { name: plugin.display_name || plugin.name })} hideLabel checked={plugin.enabled ?? true} onChange={(enabled) => setPlugin.mutate({ name: plugin.name, enabled })} />
      </div>
      <div className="grid grid-cols-1 gap-7 md:grid-cols-4">
        <div className="min-w-0 md:col-span-3">
          <Tabs
            label={t("addons.pluginTabs")}
            tabs={[
              {
                value: "overview",
                label: t("addons.overview"),
                content: (
                  <div className="flex flex-col gap-6 pt-4">
                    {plugin.description ? <p className="text-md text-ink-secondary">{plugin.description}</p> : null}
                    {SECTIONS.map((section) =>
                      section.kind === "agent" && (plugin.agents ?? []).length ? (
                        <AgentsSection key="agents" agents={plugin.agents ?? []} pluginOff={plugin.enabled === false} />
                      ) : (
                        <PartSection key={section.kind} kind={section.kind} label={section.label} parts={parts.filter((part) => part.kind === section.kind)} plugin={plugin} />
                      ),
                    )}
                  </div>
                ),
              },
              { value: "files", label: t("addons.files"), content: <div className="pt-4"><PluginFiles name={plugin.name} /></div> },
            ]}
          />
        </div>
        <aside className="flex flex-col gap-4 text-sm">
          <div><p className="text-ink-muted">{t("addons.side.source")}</p>{plugin.source.startsWith("https://") ? <a className="break-all text-accent-default hover:underline" href={plugin.source} target="_blank" rel="noreferrer noopener">{plugin.source.replace(/^https:\/\//, "")}</a> : <p className="break-all text-ink-primary">{plugin.source}</p>}</div>
          {plugin.version ? <div><p className="text-ink-muted">{t("addons.side.version")}</p><p className="text-ink-primary">{plugin.version}</p></div> : null}
          <div><p className="text-ink-muted">{t("addons.side.runs")}</p><p className="text-ink-primary">{runs.length ? runs.map((part) => part.name).join(", ") : t("addons.side.runsNothing")}</p></div>
          <div><Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate({ name: plugin.name }, { onSuccess: () => router.replace("/addons") })}>{t("addons.menu.remove")}</Button></div>
        </aside>
      </div>
    </div>
  );
}

function ConnectorPage({ id }: { id: string }) {
  const connectors = useConnectors();
  if (connectors.isPending) return <Skeleton className="h-40 w-full" />;
  const connector = (connectors.data?.connectors ?? []).find((item) => item.id === id);
  if (!connector) return <EmptyState icon="connectors" title={t("addons.gone")} />;
  return (
    <div className="flex flex-col gap-4">
      <h1 className="font-serif text-title text-ink-primary">{connector.name}</h1>
      <ul><ServerRow connector={connector} /></ul>
    </div>
  );
}

function SkillPage({ name }: { name: string }) {
  const skills = useSkills();
  if (skills.isPending) return <Skeleton className="h-40 w-full" />;
  const skill = (skills.data?.skills ?? []).find((item) => item.name === name);
  if (!skill) return <EmptyState icon="agent" title={t("addons.gone")} />;
  const inputs = skill.arguments ?? [];
  const uses = skill.used_by ?? [];
  return (
    <div className="flex flex-col gap-5">
      <h1 className="font-serif text-title text-ink-primary">{skill.name}</h1>
      <ul><SkillRow skill={skill} /></ul>
      {inputs.length ? (
        <section aria-label={t("skill.inputs")} className="flex flex-col gap-2">
          <h2 className="text-md font-medium text-ink-primary">{t("skill.inputs")}</h2>
          <ul className="flex flex-col rounded-lg border border-line-subtle bg-surface-raised px-4">
            {inputs.map((input) => (
              <li key={input.name} className="flex items-center gap-4 border-b border-line-subtle py-2 last:border-b-0">
                <code className="w-guide shrink-0 font-mono text-sm text-ink-secondary">{input.name}</code>
                <span className="text-md text-ink-secondary">{input.default ? t("skill.input.usually", { value: input.default }) : ""}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {uses.length ? (
        <section aria-label={t("skill.usedBy")} className="flex flex-col gap-2">
          <h2 className="text-md font-medium text-ink-primary">{t("skill.usedBy")}</h2>
          <ul className="flex flex-col">
            {uses.map((use) => (
              <li key={use.id} data-testid="skill-used-by" className="flex items-center gap-4 border-b border-line-subtle py-2 last:border-b-0">
                <span className="flex min-w-0 flex-1 flex-col">
                  <TextLink href={`/agent/schedules/${use.id}`} className="text-md">{use.name}</TextLink>
                  <span className="text-sm text-ink-secondary">{use.trigger}</span>
                </span>
                {use.last_result && use.last_time ? <LastResult run={{ id: 0, time: use.last_time, status: "done", result: use.last_result as never }} /> : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <section aria-label={t("skill.steps")} className="flex flex-col gap-2">
        <h2 className="text-md font-medium text-ink-primary">{t("skill.steps")}</h2>
        <TextView title={t("skill.steps")} text={skill.body} />
      </section>
    </div>
  );
}

/** One integration's own page, opened from its row on Integrations. */
export function IntegrationPage({ kind, name }: { kind: IntegrationKind; name: string }) {
  return (
    <div className="mx-auto flex max-w-page flex-col gap-5 p-6">
      <Back />
      {kind === "plugin" ? <PluginPage name={name} /> : kind === "builtin" ? <BuiltInPage name={name} /> : kind === "connector" ? <ConnectorPage id={name} /> : <SkillPage name={name} />}
    </div>
  );
}

"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState, type ReactNode } from "react";
import { ApiRequestError } from "@/ui/client/api";
import { useAddBuiltIn, useBuiltIns, useConnectors, useSetConnectorEnabled } from "@/ui/client/connectors";
import type { BuiltInIntegration, BuiltInPlugin, Connector, InstalledPlugin, InstallResult } from "@/ui/client/contracts.generated";
import { desktopApi } from "@/ui/client/desktop";
import { useLeadName } from "@/ui/client/home";
import { usePrepareMcpConnection } from "@/ui/client/mcp";
import { useBuiltInPlugins, useInstall, usePlugins, useSetAgentEnabled, useSetPluginEnabled, useSetSkillEnabled, useSkills } from "@/ui/client/work";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { AddSkill, Proposal } from "@/ui/features/agent/SkillsScreen";
import { useOutsideAgents } from "@/ui/features/addons/ConnectAgent";
import { AddServer } from "@/ui/features/connectors/ConnectorsScreen";
import { Icon, type IconName } from "@/ui/icons";
import { Badge } from "@/ui/primitives/Badge";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { Input, Textarea } from "@/ui/primitives/Input";
import { Menu } from "@/ui/primitives/Menu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Page, PageToolbar, SearchField } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Segmented } from "@/ui/primitives/Segmented";
import { Pressable } from "@/ui/primitives/Pressable";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { Switch } from "@/ui/primitives/Switch";
import { useToast } from "@/ui/primitives/Toast";
import { t, tn } from "@/ui/strings";

/** What one install did, in a sentence or a few. */
export function installSummary(done: InstallResult, lead: string): string[] {
  const lines = [t(done.kind === "plugin" ? "addons.done.plugin" : done.kind === "skill" ? "addons.done.skill" : done.kind === "marketplace" ? "addons.done.marketplace" : "addons.done.servers", { name: done.name, count: (done.choices ?? []).length })];
  const on = done.on ?? [];
  const waiting = done.waiting ?? [];
  const needs = done.needs ?? [];
  const skipped = done.skipped ?? [];
  if (on.length && done.kind !== "skill") lines.push(t("addons.done.on", { names: on.join(", ") }));
  if (waiting.length) lines.push(t("addons.done.waiting", { names: waiting.join(", ") }));
  if (needs.length) lines.push(t("addons.done.needs", { names: needs.join(", "), lead }));
  if (skipped.length) lines.push(t("addons.done.skipped", { names: skipped.join(", ") }));
  return lines;
}

/** The link box: a link, a folder, or pasted MCP settings. A marketplace lists its plugins here. */
function InstallBox() {
  const [source, setSource] = useState("");
  const [done, setDone] = useState<InstallResult | null>(null);
  const install = useInstall();
  const lead = useLeadName();
  const failed = install.error instanceof ApiRequestError ? install.error.message : install.isError ? t("addons.plugins.error") : null;
  const run = (text: string) => {
    setDone(null);
    install.mutate({ source: text }, { onSuccess: (result) => { setDone(result); if (result.kind !== "marketplace") setSource(""); } });
  };
  return (
    <div className="flex flex-col gap-3">
      <form
        aria-label={t("addons.install.action")}
        className="flex items-start gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          run(source.trim());
        }}
      >
        <div className="min-w-0 flex-1">
          <Textarea aria-label={t("addons.install.label")} placeholder={t("addons.install.placeholder")} rows={1} spellCheck={false} value={source} onChange={(event) => setSource(event.target.value)} />
        </div>
        <Button type="submit" variant="primary" loading={install.isPending} disabled={!source.trim()}>{t("addons.install.action")}</Button>
      </form>
      {done ? <div data-testid="install-result" role="status" className="flex flex-col gap-1 text-md text-ink-secondary">{installSummary(done, lead).map((line) => <p key={line}>{line}</p>)}</div> : null}
      {done?.kind === "marketplace" ? (
        <ul aria-label={t("addons.marketplace.list")} className="flex flex-col">
          {(done.choices ?? []).map((choice) => (
            <li key={choice.source} className="flex items-center gap-3 border-b border-line-subtle py-3 last:border-b-0">
              <Mark name={choice.name} />
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="text-md text-ink-primary">{choice.name}</span>
                {choice.description ? <span className="truncate text-sm text-ink-muted">{choice.description}</span> : null}
              </span>
              <Button loading={install.isPending && install.variables?.source === choice.source} onClick={() => run(choice.source)}>{t("addons.install.action")}</Button>
            </li>
          ))}
        </ul>
      ) : null}
      {failed ? <p role="alert" className="text-md text-status-danger">{failed}</p> : null}
    </div>
  );
}

/** A plugin's first letter, in place of a logo it doesn't ship. */
function Mark({ name, icon }: { name: string; icon?: IconName }) {
  return (
    <span aria-hidden className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-surface-sunken text-md font-medium text-ink-secondary">
      {icon ? <Icon name={icon} className="h-4 w-4" /> : name.slice(0, 1).toUpperCase()}
    </span>
  );
}

type Kind = "connector" | "plugin" | "skill";

export interface Item {
  key: string;
  // outside: an agent that uses NexusAI, in a group of its own.
  kind: Kind | "outside";
  title: string;
  sub: string;
  badges: string[];
  active: boolean;
  icon?: IconName;
  // The switch, when it has one.
  on?: { checked: boolean; change: (next: boolean) => void };
  href?: string;
  action?: ReactNode;
  dot?: "done" | "waiting" | "failed";
  // A plugin: whether it brings skills, or MCP servers, so it shows under those filters too.
  brings?: { skills: boolean; servers: boolean };
  // One of NexusAI's own skills: folded into one "Included" line, as Claude does.
  included?: boolean;
}

/** What a plugin brings, as Claude puts it: "Hooks, agents, local MCP server & skills". */
function brings(plugin: InstalledPlugin): string {
  const parts = plugin.parts ?? [];
  const count = (test: (kind: string, description: string) => boolean) => parts.filter((part) => test(part.kind, part.description ?? "")).length;
  const local = count((kind, said) => kind === "server" && said.startsWith(t("addons.runsHere.prefix")));
  const remote = count((kind) => kind === "server") - local;
  const listed: [Parameters<typeof tn>[0], number][] = [
    ["addons.has.hooks", count((kind) => kind === "hook")],
    ["addons.has.agents", count((kind) => kind === "agent")],
    ["addons.has.commands", count((kind) => kind === "command")],
    ["addons.has.localServers", local || (parts.length ? 0 : (plugin.servers ?? []).filter((server) => server.transport === "stdio").length)],
    ["addons.has.servers", remote || (parts.length ? 0 : (plugin.servers ?? []).filter((server) => server.transport !== "stdio").length)],
    ["addons.has.skills", parts.length ? count((kind) => kind === "skill") : (plugin.skills ?? []).length],
  ];
  const words = listed.filter(([, n]) => n > 0).map(([key, n]) => tn(key, n));
  if (!words.length) return "";
  const joined = words.length > 1 ? `${words.slice(0, -1).join(", ")} & ${words.at(-1)}` : words[0] ?? "";
  return joined.charAt(0).toUpperCase() + joined.slice(1);
}

const BUILT_IN_ICONS: Readonly<Record<string, IconName>> = { windows: "computer", browser: "globe", github: "connectors", computer: "agent" };

/** What a built-in brings, as for any plugin: "Local MCP server & skill", "Agent". */
function builtInBrings(plugin: BuiltInPlugin): string {
  const listed: [Parameters<typeof tn>[0], number][] = [
    ["addons.has.agents", (plugin.agents ?? []).length],
    ["addons.has.localServers", plugin.server ? 1 : 0],
    ["addons.has.skills", (plugin.skills ?? []).length],
  ];
  const words = listed.filter(([, n]) => n > 0).map(([key, n]) => tn(key, n));
  const joined = words.length > 1 ? `${words.slice(0, -1).join(", ")} & ${words.at(-1)}` : words[0] ?? "";
  return sentence(joined);
}

/** Text from the app, such as why an agent can't work yet, starting as a sentence does. */
export const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

function useItems(): { items: Item[]; loading: boolean } {
  const connectors = useConnectors();
  const builtIns = useBuiltIns();
  const plugins = usePlugins();
  const skills = useSkills();
  const setConnector = useSetConnectorEnabled();
  const addBuiltIn = useAddBuiltIn();
  const setPlugin = useSetPluginEnabled();
  const setSkill = useSetSkillEnabled();
  const builtInPlugins = useBuiltInPlugins();
  const setAgent = useSetAgentEnabled();
  const items = useMemo(() => {
    const found: Item[] = [];
    const installed = plugins.data?.plugins ?? [];
    const pluginOf = (test: (plugin: InstalledPlugin) => boolean) => installed.find(test)?.display_name;
    const connectorItem = (connector: Connector, extra: Partial<Item> = {}): Item => {
      const from = pluginOf((plugin) => (plugin.connector_ids ?? []).includes(connector.id));
      const state = connector.state;
      const what = connector.transport === "stdio" ? [connector.command, ...(connector.args ?? [])].join(" ") : connector.transport === "local" ? "" : connector.url ?? "";
      return {
        key: `connector-${connector.id}`,
        kind: "connector",
        title: connector.name,
        sub: [t(`connectors.state.${state}` as Parameters<typeof t>[0]), tn("connectors.tools", connector.tools?.length ?? 0), from ? t("addons.fromPlugin", { name: from }) : what].filter(Boolean).join(" · "),
        badges: [],
        active: Boolean(connector.enabled) && state !== "failed" && state !== "off",
        dot: state === "ok" ? "done" : state === "failed" ? "failed" : state === "changed" || state === "starting" ? "waiting" : undefined,
        on: { checked: Boolean(connector.enabled), change: (enabled) => setConnector.mutate({ id: connector.id, enabled }) },
        href: `/addons/connector/${encodeURIComponent(connector.id)}`,
        ...extra,
      };
    };
    // Each built-in is one plugin row: its server, skill and agents together (2026-12-02).
    for (const plugin of builtInPlugins.data?.plugins ?? []) {
      const entry = (builtIns.data?.integrations ?? []).find((item) => item.id === plugin.server);
      const base = {
        key: `builtin-${plugin.name}`,
        kind: "plugin" as const,
        title: plugin.display_name,
        badges: [t("addons.builtIn")],
        icon: BUILT_IN_ICONS[plugin.name] ?? ("agent" as IconName),
        href: `/addons/builtin/${encodeURIComponent(plugin.name)}`,
        brings: { skills: (plugin.skills ?? []).length > 0, servers: Boolean(plugin.server) },
      };
      const what = builtInBrings(plugin);
      if (entry && !entry.connector) {
        found.push({ ...builtInOffer(entry, () => addBuiltIn.mutate(entry.id), addBuiltIn.isPending), ...base, sub: [what, entry.description].filter(Boolean).join(" · ") });
        continue;
      }
      if (entry?.connector) {
        const added = entry.connector;
        found.push(connectorItem(added, { ...base, sub: [t(`connectors.state.${added.state}` as Parameters<typeof t>[0]), tn("connectors.tools", added.tools?.length ?? 0), what, entry.by].join(" · ") }));
        continue;
      }
      // An agent alone (Computer): its switch is its agents', and why one can't work yet shows.
      const agents = plugin.agents ?? [];
      const on = agents.some((agent) => agent.enabled);
      const waiting = agents.find((agent) => agent.enabled && agent.waiting)?.waiting;
      found.push({
        ...base,
        sub: [what, waiting ? sentence(waiting) : plugin.by].filter(Boolean).join(" · "),
        active: on,
        dot: waiting ? "waiting" : undefined,
        on: { checked: on, change: (enabled) => agents.forEach((agent) => setAgent.mutate({ id: agent.id, enabled })) },
      });
    }
    for (const connector of connectors.data?.connectors ?? []) {
      if (connector.kind !== "mcp" || connector.transport === "local") continue;
      found.push(connectorItem(connector));
    }
    for (const plugin of installed) {
      found.push({
        key: `plugin-${plugin.name}`,
        kind: "plugin",
        title: plugin.display_name || plugin.name,
        sub: [brings(plugin), plugin.source.replace(/^https:\/\/github\.com\//, "")].filter(Boolean).join(" · "),
        brings: { skills: (plugin.skills ?? []).length > 0, servers: (plugin.servers ?? []).length > 0 },
        badges: [],
        active: plugin.enabled ?? true,
        on: { checked: plugin.enabled ?? true, change: (enabled) => setPlugin.mutate({ name: plugin.name, enabled }) },
        href: `/addons/plugin/${encodeURIComponent(plugin.name)}`,
      });
    }
    // A built-in's skill is on its plugin's row and page, not in the Included line.
    const companions = new Set((builtInPlugins.data?.plugins ?? []).flatMap((plugin) => plugin.skills ?? []));
    for (const skill of skills.data?.skills ?? []) {
      // A plugin's skills are on its own page; the plugin is the row (2026-12-02, as in Claude).
      if (pluginOf((plugin) => (plugin.skills ?? []).includes(skill.name)) || companions.has(skill.name)) continue;
      found.push({
        key: `skill-${skill.name}`,
        kind: "skill",
        title: skill.name,
        sub: [skill.description, t(skill.origin === "yours" ? "team.yours" : "addons.included")].filter(Boolean).join(" · "),
        included: skill.origin !== "yours",
        badges: skill.problem && !skill.off ? [t("skills.off")] : [],
        active: skill.active,
        on: { checked: !skill.off, change: (enabled) => setSkill.mutate({ name: skill.name, enabled }) },
        href: `/addons/skill/${encodeURIComponent(skill.name)}`,
      });
    }
    return found;
  }, [connectors.data, builtIns.data, plugins.data, skills.data, builtInPlugins.data, setConnector, addBuiltIn, setPlugin, setSkill, setAgent]);
  return { items, loading: connectors.isPending || plugins.isPending || skills.isPending || builtInPlugins.isPending };
}

function builtInOffer(entry: BuiltInIntegration, add: () => void, pending: boolean): Item {
  return {
    key: `built-in-${entry.id}`,
    kind: "connector",
    title: entry.name,
    sub: [entry.description, entry.by].join(" · "),
    badges: [t("addons.builtIn")],
    active: false,
    icon: BUILT_IN_ICONS[entry.id] ?? "connectors",
    // Shown on every computer, so it's known to exist; offered only where it runs.
    action: entry.available ? <Button loading={pending} onClick={add}>{t("addons.connect")}</Button> : <span className="whitespace-nowrap text-sm text-ink-muted">{entry.note}</span>,
  };
}

function Row({ item }: { item: Item }) {
  const body = (
    <span className="flex min-w-0 flex-1 items-center gap-3">
      <Mark name={item.title} {...(item.icon ? { icon: item.icon } : {})} />
      <span className="flex min-w-0 flex-col">
        <span className="flex items-center gap-2 text-md text-ink-primary">
          <span className="truncate">{item.title}</span>
          {item.badges.map((badge) => <Badge key={badge}>{badge}</Badge>)}
        </span>
        <span className="flex items-center gap-2 text-sm text-ink-muted">
          {item.dot ? <StatusDot tone={item.dot} /> : null}
          <span className="truncate">{item.sub}</span>
        </span>
      </span>
    </span>
  );
  return (
    // The words, then room, then the switch: nothing else on the row (2026-12-02).
    <li data-testid={`integration-${item.kind}`} className="flex items-center gap-7 border-t border-line-subtle py-3 first:border-t-0">
      {item.href ? <Link href={item.href} className="focus-ring flex min-w-0 flex-1 rounded-md">{body}</Link> : body}
      {item.action}
      {item.on ? <Switch label={t("addons.switch", { name: item.title })} hideLabel checked={item.on.checked} onChange={item.on.change} /> : null}
    </li>
  );
}

const ORDER: readonly Kind[] = ["connector", "plugin", "skill"];
const GROUP_LABEL: Readonly<Record<Kind, Parameters<typeof t>[0]>> = { connector: "addons.group.connectors", plugin: "addons.group.plugins", skill: "addons.group.skills" };

/** after: what closes the group, such as the Included line at the end of Active. */
function Group({ title, items, after }: { title: string; items: readonly Item[]; after?: ReactNode }) {
  if (!items.length && !after) return null;
  return (
    <section aria-label={title} className="flex flex-col gap-1">
      <h2 className="text-md font-medium text-ink-primary">{title}</h2>
      {ORDER.map((kind) => {
        const mine = items.filter((item) => item.kind === kind);
        return mine.length ? (
          <div key={kind} className="flex flex-col">
            <h3 className="pt-3 text-sm text-ink-muted">{t(GROUP_LABEL[kind])}</h3>
            <ul className="flex flex-col">{mine.map((item) => <Row key={item.key} item={item} />)}</ul>
          </div>
        ) : null;
      })}
      {after}
    </section>
  );
}

const INCLUDED_NAMED = 3;

/** NexusAI's own skills, in one line that opens to them: "Included: a, b, c and 2 more". */
function Included({ items }: { items: readonly Item[] }) {
  const [open, setOpen] = useState(false);
  if (!items.length) return null;
  const names = items.map((item) => item.title);
  const line = names.length > INCLUDED_NAMED ? t("addons.includedMore", { names: names.slice(0, INCLUDED_NAMED).join(", "), count: names.length - INCLUDED_NAMED }) : t("addons.includedAll", { names: names.join(", ") });
  return (
    <section aria-label={t("addons.included")} className="flex flex-col pt-3">
      <Pressable aria-expanded={open} onClick={() => setOpen(!open)} className="focus-ring flex items-center gap-2 rounded-md py-1 text-left text-sm text-ink-muted hover:text-ink-primary">
        <Icon name={open ? "chevronDown" : "chevronRight"} className="h-4 w-4 shrink-0" />
        <span className="truncate">{line}</span>
      </Pressable>
      {open ? <ul className="flex flex-col pl-6">{items.map((item) => <Row key={item.key} item={item} />)}</ul> : null}
    </section>
  );
}

type Filter = "all" | "connectors" | "skills";

/** Integrations: plugins, connectors and skills in one list (2026-12-02). */
export function AddOnsScreen() {
  const { items, loading } = useItems();
  const skills = useSkills();
  const install = useInstall();
  const lead = useLeadName();
  const assistant = useAssistant();
  const router = useRouter();
  const toast = useToast();
  const prepare = usePrepareMcpConnection();
  const [filter, setFilter] = useState<Filter>("all");
  const [search, setSearch] = useState("");
  const [adding, setAdding] = useState<"link" | "connector" | "skill" | "upload" | null>(null);
  const [uploaded, setUploaded] = useState<InstallResult | null>(null);
  const words = search.trim().toLowerCase();
  // Neither a connector nor a skill, so those two filters leave it out.
  const outside = useOutsideAgents().filter((item) => filter === "all" && (!words || item.title.toLowerCase().includes(words)));
  // Connectors: connectors and plugins that bring servers. Skills: your skills and plugins that
  // bring skills. NexusAI's own skills fold into one Included line under All and Skills.
  const fits = (item: Item) =>
    filter === "all" ||
    (filter === "connectors" ? item.kind === "connector" || Boolean(item.brings?.servers) : item.kind === "skill" || Boolean(item.brings?.skills));
  const matched = items.filter((item) => fits(item) && (!words || `${item.title} ${item.sub}`.toLowerCase().includes(words)));
  // NexusAI's own skills fold into one Included line at the end of Active; one turned off is a
  // row under Not active like anything else (2026-12-02).
  const included = matched.filter((item) => item.included && item.active);
  const shown = matched.filter((item) => !item.included || !item.active);
  const proposals = skills.data?.proposals ?? [];
  const upload = async () => {
    const folder = await desktopApi()?.pickFolder?.();
    if (folder) install.mutate({ source: folder }, { onSuccess: setUploaded });
    else if (!desktopApi()?.pickFolder) setAdding("upload");
  };
  // Installing from a link is one of the ways to add, not a box of its own on the page (2026-12 look).
  const addItems: MenuItem[] = [
    { id: "link", label: t("addons.add.link"), onSelect: () => setAdding("link") },
    { id: "connector", label: t("addons.add.connector"), onSelect: () => setAdding("connector") },
    { id: "skill", label: t("addons.add.skill"), onSelect: () => setAdding("skill") },
    { id: "upload", label: t("addons.add.upload"), onSelect: () => void upload() },
    { id: "agent", label: t("outside.add"), divider: true, onSelect: () => prepare.mutate(undefined, { onSuccess: (agent) => router.push(`/addons/agent/${agent.id}`), onError: (error) => toast({ title: error.message, tone: "danger" }) }) },
    { id: "make", label: t("addons.install.make", { name: lead }), divider: true, onSelect: () => assistant.start({ text: t("addons.install.makePrompt"), title: t("addons.install.makePrompt") }) },
  ];
  return (
    <Page label={t("nav.addons")}>
      <PageHeader title={t("nav.addons")} summary={t("addons.summary")} action={<Menu label={t("addons.add")} trigger={<Button variant="primary"><Icon name="add" className="h-4 w-4" />{t("addons.add")}</Button>} items={addItems} />} />
      {uploaded ? <div role="status" className="flex flex-col gap-1 text-md text-ink-secondary">{installSummary(uploaded, lead).map((line) => <p key={line}>{line}</p>)}</div> : null}
      <PageToolbar
        search={<SearchField label={t("addons.search")} value={search} onChange={setSearch} />}
        filters={<Segmented label={t("addons.filter")} hideLabel value={filter} options={[{ value: "all", label: t("addons.filter.all") }, { value: "connectors", label: t("addons.filter.connectors") }, { value: "skills", label: t("addons.filter.skills") }]} onChange={setFilter} />}
      />
      {proposals.length ? (
        <section aria-label={t("skills.waiting")} className="flex flex-col gap-3">
          <h2 className="text-md font-medium text-ink-primary">{t("skills.waiting")}</h2>
          <ul className="flex flex-col gap-3">{proposals.map((item) => <Proposal key={item.id} proposal={item} />)}</ul>
        </section>
      ) : null}
      {outside.length ? (
        <section aria-label={t("outside.group")} className="flex flex-col">
          <h2 className="text-md font-medium text-ink-primary">{t("outside.group")}</h2>
          <ul className="flex flex-col pt-1">{outside.map((item) => <Row key={item.key} item={item} />)}</ul>
        </section>
      ) : null}
      {loading ? <Skeleton className="h-7 w-full" /> : shown.length || included.length ? (
        <div className="flex flex-col gap-6">
          <Group title={t("addons.active")} items={shown.filter((item) => item.active)} after={included.length ? <Included items={included} /> : undefined} />
          <Group title={t("addons.notActive")} items={shown.filter((item) => !item.active)} />
        </div>
      ) : outside.length ? null : <EmptyState icon="connectors" title={t(words ? "addons.noMatch" : "addons.empty")} />}
      <Dialog title={t("addons.add.link")} description={t("addons.install.label")} open={adding === "link"} onOpenChange={(open) => setAdding(open ? "link" : null)}><InstallBox /></Dialog>
      <AddServer open={adding === "connector"} onOpenChange={(open) => setAdding(open ? "connector" : null)} />
      <Dialog title={t("skills.add")} open={adding === "skill"} onOpenChange={(open) => setAdding(open ? "skill" : null)}><AddSkill /></Dialog>
      <Dialog title={t("addons.add.upload")} description={t("addons.upload.hint")} open={adding === "upload"} onOpenChange={(open) => setAdding(open ? "upload" : null)}><InstallBox /></Dialog>
    </Page>
  );
}

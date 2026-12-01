"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useConnectors } from "@/ui/client/connectors";
import type { InstalledPlugin, PluginPart } from "@/ui/client/contracts.generated";
import { usePluginFile, usePluginFiles, usePlugins, useRemovePlugin, useSetPluginEnabled, useSetSkillEnabled, useSkills } from "@/ui/client/work";
import { SkillRow } from "@/ui/features/agent/SkillsScreen";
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

export type IntegrationKind = "plugin" | "connector" | "skill";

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
        <span aria-hidden className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-surface-sunken font-serif text-xl text-ink-secondary">{(plugin.display_name || plugin.name).slice(0, 1).toUpperCase()}</span>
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
                    {SECTIONS.map((section) => <PartSection key={section.kind} kind={section.kind} label={section.label} parts={parts.filter((part) => part.kind === section.kind)} plugin={plugin} />)}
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
  return (
    <div className="flex flex-col gap-4">
      <h1 className="font-serif text-title text-ink-primary">{skill.name}</h1>
      <ul><SkillRow skill={skill} /></ul>
    </div>
  );
}

/** One integration's own page, opened from its row on Integrations. */
export function IntegrationPage({ kind, name }: { kind: IntegrationKind; name: string }) {
  return (
    <div className="mx-auto flex max-w-page flex-col gap-5 p-6">
      <Back />
      {kind === "plugin" ? <PluginPage name={name} /> : kind === "connector" ? <ConnectorPage id={name} /> : <SkillPage name={name} />}
    </div>
  );
}

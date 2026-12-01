"use client";

import type { BuiltInIntegration, Connector } from "@/ui/client/contracts.generated";
import { useAddBuiltIn, useBuiltIns, useSetConnectorEnabled } from "@/ui/client/connectors";
import { usePermissions } from "@/ui/client/sessions";
import { Button } from "@/ui/primitives/Button";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Icon } from "@/ui/icons";
import { Progress } from "@/ui/primitives/Progress";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { t, tn } from "@/ui/strings";
import type { IconName } from "@/ui/icons/names";

const ICONS: Readonly<Record<string, IconName>> = { windows: "computer", browser: "globe" };

/** What its tools are set to: the ones that can change anything start as Ask. */
function ToolLevels({ connector }: { connector: Connector }) {
  const permissions = usePermissions();
  const tools = connector.tools ?? [];
  const asking = tools.filter((tool) => permissions.data?.tools?.[tool.id] === "ask").map((tool) => tool.name);
  const allowed = tools.filter((tool) => !asking.includes(tool.name)).map((tool) => tool.name);
  if (!tools.length) return null;
  return (
    <p className="border-t border-line-subtle pt-2 text-sm leading-relaxed text-ink-secondary">
      <span className="font-medium text-ink-primary">{t("builtIn.allowed")}:</span> {allowed.join(", ")}
      {asking.length ? (
        <>
          <br />
          <span className="font-medium text-ink-primary">{t("builtIn.askFirst")}:</span> {asking.join(", ")} <span className="text-status-warning">· {t("builtIn.askFirst.note")}</span>
        </>
      ) : null}
    </p>
  );
}

function State({ entry }: { entry: BuiltInIntegration }) {
  const add = useAddBuiltIn();
  const enable = useSetConnectorEnabled();
  const connector = entry.connector;
  if (!entry.available) return <span className="text-sm text-ink-muted">{t("builtIn.notHere")}</span>;
  if (!connector) {
    return <Button variant="primary" loading={add.isPending} onClick={() => add.mutate(entry.id)}>{t("builtIn.add")}</Button>;
  }
  if (connector.state === "starting") return <span className="flex items-center gap-2 text-sm text-agent-waiting"><StatusDot tone="waiting" />{t("builtIn.settingUp")}</span>;
  if (connector.state === "failed") return <Button variant="secondary" loading={add.isPending} onClick={() => add.mutate(entry.id)}>{t("builtIn.tryAgain")}</Button>;
  if (!connector.enabled) return <Button variant="secondary" loading={enable.isPending} onClick={() => enable.mutate({ id: connector.id, enabled: true })}>{t("builtIn.turnOn")}</Button>;
  return (
    <span className="flex items-center gap-3">
      <span className="flex items-center gap-2 text-sm text-status-success"><StatusDot tone="done" />{t("builtIn.running")}</span>
      <Button variant="quiet" loading={enable.isPending} onClick={() => enable.mutate({ id: connector.id, enabled: false })}>{t("builtIn.turnOff")}</Button>
    </span>
  );
}

function BuiltInCard({ entry }: { entry: BuiltInIntegration }) {
  const connector = entry.connector;
  const by = connector?.state === "ok" && connector.enabled ? t("builtIn.on", { tools: tn("connectors.tools", connector.tools?.length ?? 0) }) : connector && !connector.enabled ? t("builtIn.off") : entry.by;
  return (
    <li data-testid={`built-in-${entry.id}`} className="flex flex-col gap-3 rounded-lg bg-surface-lit p-4">
      <div className="flex items-start gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-surface-sunken text-ink-secondary"><Icon name={ICONS[entry.id] ?? "connectors"} className="h-5 w-5" /></span>
        <div className="flex min-w-0 flex-col">
          <span className="text-md font-medium text-ink-primary">{entry.name}</span>
          <span className="text-sm text-ink-muted">{by}</span>
        </div>
      </div>
      <p className="text-md text-ink-secondary">{entry.description}</p>
      {connector?.state === "starting" ? (
        <div className="flex flex-col gap-1">
          <Progress label={t("builtIn.adding", { name: entry.name })} quiet />
          <span className="text-sm text-ink-muted">{t("builtIn.settingUp.note")}</span>
        </div>
      ) : null}
      {connector?.state === "failed" && connector.detail ? <p className="text-sm text-status-danger">{connector.detail}</p> : null}
      {connector?.state === "changed" ? <p className="text-sm text-status-warning">{t("builtIn.changed")}</p> : null}
      <div className="flex items-center justify-between gap-3">
        <span className="text-sm text-ink-muted">{entry.note}</span>
        <State entry={entry} />
      </div>
      {connector?.state === "ok" && connector.enabled ? <ToolLevels connector={connector} /> : null}
    </li>
  );
}

/** Integrations NexusAI sets up by itself: one click, nothing to install or keep running. */
export function BuiltIns() {
  const built = useBuiltIns();
  if (built.isPending) return <Skeleton className="h-24 w-full" />;
  if (built.isError) return <ErrorState title={t("addons.plugins.error")} onRetry={() => void built.refetch()} />;
  return (
    <ul aria-label={t("builtIn.list")} className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {built.data.integrations.map((entry) => <BuiltInCard key={entry.id} entry={entry} />)}
    </ul>
  );
}

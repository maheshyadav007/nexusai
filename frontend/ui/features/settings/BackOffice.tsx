"use client";

import type { ReactNode } from "react";
import { useSearchParams } from "next/navigation";

import { ActivityScreen } from "@/ui/features/agent/BackgroundScreens";
import { AgentsChart } from "@/ui/features/agent/AgentsChart";
import { TeamTasks } from "@/ui/features/agent/TeamScreens";
import { Tabs } from "@/ui/primitives/Tabs";
import { FeedbackScreen } from "@/ui/features/agent/FeedbackScreen";
import { CockpitScreen } from "@/ui/features/cockpit/CockpitScreen";
import { LogsScreen } from "@/ui/features/logs/LogsScreen";
import { PanelBoard } from "@/ui/features/panels/PanelBoard";
import { EmbeddedPage, Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { t } from "@/ui/strings";
import { UsageSettings } from "./AgentSettings";
import { BudgetCard, ContextCard } from "./AgentRunSettings";
import { SectionedBody, type Section } from "./Sectioned";
import { DeveloperSettings, ResourceSettings } from "./SystemSettings";

// A whole screen as one part: inside Back office it keeps its content and drops its own frame.
const embed = (screen: () => ReactNode) => () => <EmbeddedPage>{screen()}</EmbeddedPage>;

/** How the agents work inside: what most people never need, kept out of Settings and the sidebar
 *  and opened from the account menu (2026-12 look). The same template as Settings. */
/** Back office › Agents (IL-40): the team as a chart, the work they gave each other, and how
 *  much of a chat and of a task they get. */
function AgentsScreen() {
  // Links name a tab (?tab=tasks), as the agents' own notices do.
  const tab = useSearchParams().get("tab");
  return (
    <Tabs
      {...(tab === "tasks" || tab === "thinking" ? { defaultValue: tab } : {})}
      label={t("agentsChart.tabs")}
      tabs={[
        { value: "agents", label: t("agentsChart.tab.agents"), content: <AgentsChart /> },
        { value: "tasks", label: t("agentsChart.tab.tasks"), content: <TeamTasks /> },
        { value: "thinking", label: t("agentsChart.tab.thinking"), content: <div className="flex flex-col gap-4"><ContextCard /><BudgetCard /></div> },
      ]}
    />
  );
}

const SECTIONS: readonly Section[] = [
  { id: "agents", label: "backoffice.nav.agents", parts: [{ id: "agents-chart", title: "backoffice.nav.agents", find: ["team.tasks.title", "context.title", "budgets.title"], content: () => <AgentsScreen /> }] },
  { id: "overview", label: "backoffice.nav.overview", parts: [{ id: "cockpit", title: "nav.cockpit", find: ["cockpit.health"], content: embed(() => <CockpitScreen />) }] },
  { id: "feedback", label: "backoffice.nav.feedback", parts: [{ id: "feedback-log", title: "feedback.title", content: () => <FeedbackScreen /> }] },
  { id: "activity", label: "backoffice.nav.activity", parts: [{ id: "activity-log", title: "nav.activity", content: embed(() => <ActivityScreen />) }] },
  { id: "logs", label: "backoffice.nav.logs", parts: [{ id: "logs-view", title: "nav.logs", find: ["logs.tab.events"], content: embed(() => <LogsScreen />) }] },
  { id: "panels", label: "backoffice.nav.panels", parts: [{ id: "panel-board", title: "nav.panels", content: embed(() => <PanelBoard />) }] },
  {
    id: "usage",
    label: "backoffice.nav.usage",
    parts: [
      { id: "model-use", title: "usage.title", find: ["usage.cap"], content: () => <UsageSettings /> },
      { id: "resources", title: "resources.title", find: ["resources.battery"], content: () => <ResourceSettings /> },
    ],
  },
  { id: "developers", label: "backoffice.nav.developers", developer: true, parts: [{ id: "developer", title: "developer.title", find: ["developer.show"], content: () => <DeveloperSettings /> }] },
];

export function BackOffice() {
  return (
    <Page wide label={t("backoffice.title")}>
      <PageHeader title={t("backoffice.title")} summary={t("backoffice.summary")} />
      <SectionedBody sections={SECTIONS} base="/backoffice" label={t("backoffice.title")} />
    </Page>
  );
}

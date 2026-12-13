"use client";

import type { ReactNode } from "react";

import { ActivityScreen, AgentChannelScreen } from "@/ui/features/agent/BackgroundScreens";
import { FeedbackScreen } from "@/ui/features/agent/FeedbackScreen";
import { CockpitScreen } from "@/ui/features/cockpit/CockpitScreen";
import { LogsScreen } from "@/ui/features/logs/LogsScreen";
import { PanelBoard } from "@/ui/features/panels/PanelBoard";
import { EmbeddedPage, Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { t } from "@/ui/strings";
import { UsageSettings } from "./AgentSettings";
import { BudgetCard, ContextCard, MailAgentCard } from "./AgentRunSettings";
import { LocalModelSettings } from "./LocalModelSettings";
import { SectionedBody, type Section } from "./Sectioned";
import { DeveloperSettings, ResourceSettings } from "./SystemSettings";

// A whole screen as one part: inside Back office it keeps its content and drops its own frame.
const embed = (screen: () => ReactNode) => () => <EmbeddedPage>{screen()}</EmbeddedPage>;

/** How the agents work inside: what most people never need, kept out of Settings and the sidebar
 *  and opened from the account menu (2026-12 look). The same template as Settings. */
const SECTIONS: readonly Section[] = [
  {
    id: "agents",
    label: "backoffice.nav.agents",
    parts: [
      { id: "channel", title: "nav.channel", find: ["team.title", "team.tasks.title", "skills.title"], content: embed(() => <AgentChannelScreen />) },
      { id: "mail-agent", title: "backoffice.part.mailAgent", content: () => <MailAgentCard /> },
    ],
  },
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
  {
    id: "thinking",
    label: "backoffice.nav.thinking",
    parts: [
      { id: "context", title: "context.title", content: () => <ContextCard /> },
      { id: "budgets", title: "budgets.title", find: ["budgets.task", "budgets.long", "budgets.daily"], content: () => <BudgetCard /> },
      { id: "local-models", title: "semantic.title", find: ["semantic.choose"], content: () => <LocalModelSettings /> },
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

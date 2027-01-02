"use client";

import type { ReactNode } from "react";

import { ActivityScreen } from "@/ui/features/agent/BackgroundScreens";
import { FeedbackScreen } from "@/ui/features/agent/FeedbackScreen";
import { CockpitScreen } from "@/ui/features/cockpit/CockpitScreen";
import { LogsScreen } from "@/ui/features/logs/LogsScreen";
import { PanelBoard } from "@/ui/features/panels/PanelBoard";
import { EmbeddedPage, Page, PageBar } from "@/ui/primitives/Page";
import { t } from "@/ui/strings";
import { UsageSettings } from "./AgentSettings";
import { SectionedBody, type Section } from "./Sectioned";
import { DeveloperSettings, ResourceSettings } from "./SystemSettings";

// A whole screen as one part: inside Back office it keeps its content and drops its own frame.
const embed = (screen: () => ReactNode) => () => <EmbeddedPage>{screen()}</EmbeddedPage>;

/** How the agents work inside: what most people never need, kept out of Settings and the sidebar
 *  and opened from the account menu (2026-12 look). The same template as Settings. The team
 *  itself lives in Posty › Agents. */
const SECTIONS: readonly Section[] = [
  { id: "overview", label: "backoffice.nav.overview", parts: [{ id: "cockpit", title: "nav.cockpit", find: ["cockpit.health"], content: embed(() => <CockpitScreen />) }] },
  { id: "feedback", label: "backoffice.nav.feedback", parts: [{ id: "feedback-log", title: "feedback.title", content: () => <FeedbackScreen /> }] },
  { id: "activity", label: "backoffice.nav.activity", parts: [{ id: "activity-log", title: "nav.activity", content: embed(() => <ActivityScreen />) }] },
  { id: "logs", label: "backoffice.nav.logs", parts: [{ id: "logs-view", title: "nav.logs", find: ["logs.tab.events"], content: embed(() => <LogsScreen />) }] },
  { id: "panels", label: "backoffice.nav.panels", parts: [{ id: "panel-board", title: "nav.panels", content: embed(() => <PanelBoard />) }] },
  {
    id: "usage",
    label: "backoffice.nav.usage",
    parts: [
      { id: "model-use", title: "usage.title", find: ["usage.cap", "usage.cap.agent", "usage.cap.amount"], content: () => <UsageSettings /> },
      { id: "resources", title: "resources.title", find: ["resources.battery"], content: () => <ResourceSettings /> },
    ],
  },
  { id: "developers", label: "backoffice.nav.developers", developer: true, parts: [{ id: "developer", title: "developer.title", find: ["developer.show"], content: () => <DeveloperSettings /> }] },
];

export function BackOffice() {
  return (
    <Page workspace label={t("backoffice.title")}>
      <PageBar title={t("backoffice.title")} />
      <div className="quiet-scroll min-h-0 flex-1 overflow-y-auto px-6 py-4">
        <SectionedBody sections={SECTIONS} base="/backoffice" label={t("backoffice.title")} />
      </div>
    </Page>
  );
}

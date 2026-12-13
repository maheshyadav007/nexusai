"use client";

import { useSearchParams } from "next/navigation";
import { AgentsChart } from "@/ui/features/agent/AgentsChart";
import { TeamTasks } from "@/ui/features/agent/TeamScreens";
import { BudgetCard, ContextCard } from "@/ui/features/settings/AgentRunSettings";
import { Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Tabs } from "@/ui/primitives/Tabs";
import { t } from "@/ui/strings";

/** Posty › Agents (IL-40): the team as a chart, the work they gave each other, and how much of a
 *  chat and of a task they get. Moved out of Back office beside Sessions and Memory (2026-12-13). */
export function AgentsScreen() {
  // Links name a tab (?tab=tasks), as the agents' own notices do.
  const tab = useSearchParams().get("tab");
  return (
    <Page wide label={t("nav.agents")}>
      <PageHeader title={t("nav.agents")} />
      <Tabs
        {...(tab === "tasks" || tab === "thinking" ? { defaultValue: tab } : {})}
        label={t("agentsChart.tabs")}
        tabs={[
          { value: "agents", label: t("agentsChart.tab.agents"), content: <AgentsChart /> },
          { value: "tasks", label: t("agentsChart.tab.tasks"), content: <TeamTasks /> },
          { value: "thinking", label: t("agentsChart.tab.thinking"), content: <div className="flex flex-col gap-4"><ContextCard /><BudgetCard /></div> },
        ]}
      />
    </Page>
  );
}

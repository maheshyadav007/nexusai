"use client";

import { useSearchParams } from "next/navigation";
import { AgentsChart } from "@/ui/features/agent/AgentsChart";
import { TeamTasks } from "@/ui/features/agent/TeamScreens";
import { ContextCard } from "@/ui/features/settings/AgentRunSettings";
import { AgentChatsList } from "@/ui/features/sessions/SessionsScreen";
import { Page } from "@/ui/primitives/Page";
import { Tabs } from "@/ui/primitives/Tabs";
import { t } from "@/ui/strings";

/** Posty › Agents (IL-40): the team as a chart, the work they gave each other, their own chats
 *  (moved from Sessions, 2026-12-14), and how much of a chat and of a task they get. Moved out of Back office beside Sessions and Memory (2026-12-13). */
export function AgentsScreen() {
  // Links name a tab (?tab=tasks), as the agents' own notices do.
  const tab = useSearchParams().get("tab");
  return (
    <Page workspace label={t("nav.agents")}>
      <Tabs
        fill
        {...(tab === "tasks" || tab === "thinking" || tab === "chats" ? { defaultValue: tab } : {})}
        label={t("agentsChart.tabs")}
        bar={{ lead: t("nav.agents") }}
        tabs={[
          { value: "agents", label: t("agentsChart.tab.agents"), content: <AgentsChart /> },
          { value: "tasks", label: t("agentsChart.tab.tasks"), content: <div className="quiet-scroll min-h-0 flex-1 overflow-y-auto px-6 py-4"><TeamTasks /></div> },
          { value: "chats", label: t("sessions.agentChats"), content: <div className="quiet-scroll min-h-0 flex-1 overflow-y-auto px-4 py-4"><AgentChatsList /></div> },
          { value: "thinking", label: t("agentsChart.tab.thinking"), content: <div className="quiet-scroll flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-6 py-4"><ContextCard /></div> },
        ]}
      />
    </Page>
  );
}

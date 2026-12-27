"use client";

import { useSearchParams } from "next/navigation";
import { AgentsChart } from "@/ui/features/agent/AgentsChart";
import { WorkList } from "@/ui/features/agent/WorkList";
import { ContextCard } from "@/ui/features/settings/AgentRunSettings";
import { Page } from "@/ui/primitives/Page";
import { Tabs } from "@/ui/primitives/Tabs";
import { t } from "@/ui/strings";

/** Posty › Agents (IL-40): all their work and chats in one list (2026-12-26), the team as a chart,
 *  and how much of a chat and of a task they get. Beside Sessions and Memory (2026-12-13). */
export function AgentsScreen() {
  // Links name a tab. Older ones (?tab=tasks, ?tab=chats) mean what the first tab now shows.
  const tab = useSearchParams().get("tab");
  return (
    <Page workspace label={t("nav.agents")}>
      <Tabs
        fill
        {...(tab === "agents" || tab === "thinking" ? { defaultValue: tab } : {})}
        label={t("agentsChart.tabs")}
        bar={{ lead: t("nav.agents") }}
        tabs={[
          { value: "work", label: t("work.tab"), content: <div className="quiet-scroll min-h-0 flex-1 overflow-y-auto px-7 pb-7 pt-6"><div className="mx-auto w-full max-w-reading"><WorkList /></div></div> },
          { value: "agents", label: t("agentsChart.tab.agents"), content: <AgentsChart /> },
          { value: "thinking", label: t("agentsChart.tab.thinking"), content: <div className="quiet-scroll flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-6 py-4"><ContextCard /></div> },
        ]}
      />
    </Page>
  );
}

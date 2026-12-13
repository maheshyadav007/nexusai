"use client";

import { useSearchParams } from "next/navigation";
import { AgentKnows, AgentSees } from "./AgentKnows";
import { MemoryTable } from "./MemoryTable";
import { Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Tabs } from "@/ui/primitives/Tabs";
import { t } from "@/ui/strings";

export function MemoryScreen() {
  const params = useSearchParams();
  const filters = { ...(params.get("agent") ? { agent: params.get("agent") ?? "" } : {}), ...(params.get("who") ? { who: params.get("who") ?? "" } : {}) };
  // What it knows and What it sees stay here until the agent page takes them (step 9, IL-2).
  return (
    <Page wide label={t("nav.memory")}>
      <PageHeader title={t("nav.memory")} />
      <Tabs defaultValue="memory" label={t("nav.memory")} tabs={[{ value: "memory", label: t("memory.title"), content: <MemoryTable initial={filters} /> }, { value: "knows", label: t("knows.title"), content: <AgentKnows /> }, { value: "sees", label: t("knows.sees.title"), content: <AgentSees /> }]} />
    </Page>
  );
}

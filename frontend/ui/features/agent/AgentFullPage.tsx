"use client";

import { useSearchParams } from "next/navigation";
import { AgentPage } from "@/ui/features/agent/AgentPage";
import { Page } from "@/ui/primitives/Page";

/** "Open full page" from the Agents chart: the same agent page, wide. ?tab= opens one tab. */
export function AgentFullPage({ id }: { id: string }) {
  const tab = useSearchParams().get("tab");
  return (
    <Page wide>
      <AgentPage id={id} {...(tab ? { opening: tab } : {})} />
    </Page>
  );
}

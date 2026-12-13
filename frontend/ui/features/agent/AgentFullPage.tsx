"use client";

import { AgentPage } from "@/ui/features/agent/AgentPage";
import { Page } from "@/ui/primitives/Page";

/** "Open full page" from the Agents chart: the same agent page, wide. */
export function AgentFullPage({ id }: { id: string }) {
  return (
    <Page wide>
      <AgentPage id={id} />
    </Page>
  );
}

import type { ReactNode } from "react";
import { AgentToasts } from "@/ui/features/assistant/AgentToasts";
import { AssistantDock, AssistantRoom } from "@/ui/features/assistant/AssistantDock";
import { AssistantProvider } from "@/ui/features/assistant/AssistantProvider";
import { Shortcuts } from "@/ui/features/assistant/Shortcuts";
import { HideFromAiProvider } from "@/ui/features/mail/HideFromAi";
import { SourcePreviewProvider } from "@/ui/features/sources/SourcePreviewProvider";
import { SearchBox } from "@/ui/features/search/SearchBox";
import { SetupRow } from "@/ui/features/today/FinishSetup";
import { TodayRow } from "@/ui/features/today/TodayRow";
import { WaitingInbox } from "@/ui/features/today/WaitingInbox";
import { AppGate } from "@/ui/shell/AppGate";
import { AppShell } from "@/ui/shell/AppShell";
import { NotificationCenter } from "@/ui/shell/NotificationCenter";
import { ProblemMenu } from "@/ui/shell/ProblemMenu";

export default function AppLayout({ children, modal }: { children: ReactNode; modal: ReactNode }) {
  return (
    <AppGate>
      <AssistantProvider>
        <SourcePreviewProvider>
          <HideFromAiProvider>
            <AppShell room={<AssistantRoom />} search={<SearchBox />} waiting={<WaitingInbox />} notifications={<NotificationCenter />} problems={<ProblemMenu />} today={<TodayRow />} setup={<SetupRow />}>{children}</AppShell>
            {modal}
            <AgentToasts />
            <AssistantDock />
            <Shortcuts />
          </HideFromAiProvider>
        </SourcePreviewProvider>
      </AssistantProvider>
    </AppGate>
  );
}

"use client";

import { useDeveloperOptions } from "@/ui/client/settings";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import type { ReactNode } from "react";
import { ErrorBoundary } from "@/ui/primitives/ErrorBoundary";
import { Card } from "@/ui/primitives/Card";
import { Dialog } from "@/ui/primitives/Dialog";
import { ActiveMark, Rise } from "@/ui/primitives/Motion";
import { useAgentName } from "@/ui/client/work";
import { t, type StringKey } from "@/ui/strings";
import { ConnectorsContent } from "@/ui/features/connectors/ConnectorsScreen";
import { CategorySettings } from "./CategorySettings";
import { GuardSettings, NotificationSettings, PermissionsSettings, SendCheckSettingsCard, UsageSettings } from "./AgentSettings";
import { ContextCard, MailAgentCard } from "./AgentRunSettings";
import { AppearanceSettings } from "./AppearanceSettings";
import { LocalModelSettings } from "./LocalModelSettings";
import { ModelSettings } from "./ModelSettings";
import { KeyboardSettings, PreferencesSettings } from "./PreferencesSettings";
import { QuickAskSettings } from "./QuickAskSettings";
import { ProfileForm } from "./ProfileForm";
import { MeSettings } from "./MeSettings";
import { RulesSettings } from "./RulesSettings";
import { YourAgents } from "./YourAgents";
import { AboutSettings, ComputerSettings, DeveloperSettings, HomeSettings, NetworkSettings, ResetSettings, ResourceSettings } from "./SystemSettings";

// A section about one agent names its id, and its label takes that agent's name from its card.
const SECTIONS: readonly { id: string; group: StringKey; label: StringKey; agent?: string; developer?: boolean; content: () => ReactNode }[] = [
  { id: "appearance", group: "settings.group.you", label: "settings.appearance.title", content: () => <AppearanceSettings /> },
  {
    id: "profile", group: "settings.group.you",
    label: "settings.section.profile",
    content: () => (
      <Card title={t("settings.section.profile")} description={t("setup.profile.description")}>
        <ProfileForm action={t("settings.save")} />
      </Card>
    ),
  },
  { id: "preferences", group: "settings.group.you", label: "settings.section.preferences", content: () => <div className="flex flex-col gap-4"><PreferencesSettings /><KeyboardSettings /><QuickAskSettings /></div> },
  { id: "connectors", group: "settings.group.mail", label: "nav.connectors", content: () => <ConnectorsContent /> },
  { id: "categories", group: "settings.group.mail", label: "nav.categories", content: () => <CategorySettings /> },
  { id: "rules", group: "settings.group.mail", label: "settings.section.rules", content: () => <RulesSettings /> },
  { id: "me", group: "settings.group.mail", label: "me.title", content: () => <MeSettings /> },
  { id: "send-checks", group: "settings.group.mail", label: "checks.title", content: () => <SendCheckSettingsCard /> },
  { id: "agents", group: "settings.group.agents", label: "settings.section.agents", content: () => <YourAgents /> },
  { id: "models", group: "settings.group.agents", label: "settings.models.title", content: () => <ModelSettings /> },
  { id: "local-models", group: "settings.group.agents", label: "semantic.title", content: () => <LocalModelSettings /> },
  { id: "mail-agent", group: "settings.group.agents", label: "agentRuns.mail.title", agent: "mail", content: () => <MailAgentCard /> },
  { id: "context", group: "settings.group.agents", label: "context.title", content: () => <ContextCard /> },
  { id: "permissions", group: "settings.group.agents", label: "permissions.title", content: () => <PermissionsSettings /> },
  { id: "guard", group: "settings.group.agents", label: "guard.title", content: () => <GuardSettings /> },
  { id: "usage", group: "settings.group.agents", label: "usage.title", content: () => <UsageSettings /> },
  { id: "notifications", group: "settings.group.agents", label: "notifications.title", content: () => <NotificationSettings /> },
  { id: "home", group: "settings.group.system", label: "settings.section.home", content: () => <div className="flex flex-col gap-4"><HomeSettings /><ComputerSettings /></div> },
  { id: "resources", group: "settings.group.system", label: "resources.title", content: () => <ResourceSettings /> },
  { id: "network", group: "settings.group.system", label: "settings.section.network", content: () => <NetworkSettings /> },
  { id: "reset", group: "settings.group.system", label: "reset.title", content: () => <ResetSettings /> },
  { id: "about", group: "settings.group.system", label: "settings.section.about", content: () => <AboutSettings /> },
  { id: "developer", group: "settings.group.developer", label: "developer.title", developer: true, content: () => <DeveloperSettings /> },
];

function SettingsBody({ overPage = false }: { overPage?: boolean }) {
  const requested = useSearchParams().get("section");
  const agentName = useAgentName();
  const developer = useDeveloperOptions();
  const sections = SECTIONS.filter((section) => developer || !section.developer);
  const current = sections.find((section) => section.id === requested) ?? (sections[0] as (typeof SECTIONS)[number]);
  return (
      <div className={`flex items-stretch gap-0 ${overPage ? "min-h-0 flex-1" : ""}`}>
        <nav aria-label={t("settings.title")} className={`w-rail-wide shrink-0 p-3 ${overPage ? "h-full overflow-y-auto" : "sticky top-0"}`}>
          <div className="flex flex-col gap-5">
            {[...new Set(sections.map((section) => section.group))].map((group) => (
              <div key={group} className="border-b border-line-subtle pb-4 last:border-b-0 last:pb-0">
                <p className="mb-1 px-3 text-sm text-ink-muted">{t(group)}</p>
                <ul className="flex flex-col gap-px">
                  {sections.filter((section) => section.group === group).map((section) => (
                    <li key={section.id}>
                      <Link
                        href={`/settings?section=${section.id}`}
                        replace={overPage}
                        scroll={!overPage}
                        aria-current={section.id === current.id ? "page" : undefined}
                        className={`focus-ring relative block rounded-md px-3 py-1 text-md transition-colors duration-fast ${section.id === current.id ? "font-medium text-ink-primary" : "text-ink-secondary hover:bg-hover hover:text-ink-primary"}`}
                      >
                        {section.id === current.id ? <ActiveMark group="settings-active" /> : null}
                        <span className="relative">{t(section.label, { agent: agentName(section.agent) })}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </nav>
        <div className={`min-w-0 flex-1 pl-6 ${overPage ? "h-full overflow-y-auto" : ""}`}>
          <ErrorBoundary key={current.id}>
            <Rise key={current.id}>{current.content()}</Rise>
          </ErrorBoundary>
        </div>
      </div>
  );
}

export function SettingsLayout() {
  return (
    <div className="mx-auto flex max-w-page flex-col gap-5 p-6">
      <h1 className="font-serif text-display text-ink-primary">{t("settings.title")}</h1>
      <SettingsBody />
    </div>
  );
}

/** Settings as a frosted panel over whatever you were doing. Closing goes back to it. */
export function SettingsModal() {
  const router = useRouter();
  return (
    <Dialog title={t("settings.title")} shape="glass" open onOpenChange={(open) => (open ? null : router.back())}>
      <SettingsBody overPage />
    </Dialog>
  );
}

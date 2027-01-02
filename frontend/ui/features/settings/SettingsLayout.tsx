"use client";

import { useRouter } from "next/navigation";
import { Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Dialog } from "@/ui/primitives/Dialog";
import { t } from "@/ui/strings";
import { ConnectorsContent } from "@/ui/features/connectors/ConnectorsScreen";
import { FoldersScreen } from "@/ui/features/mail/FoldersScreen";
import { GuardSettings, NotificationSettings, PermissionsSettings, SendCheckSettingsCard } from "./AgentSettings";
import { AppearanceSettings } from "./AppearanceSettings";
import { MessengerSettings } from "./MessengerSettings";
import { ModelSettings } from "./ModelSettings";
import { LocalModelSettings } from "./LocalModelSettings";
import { KeyboardSettings, PreferencesSettings } from "./PreferencesSettings";
import { QuickAskSettings } from "./QuickAskSettings";
import { NamedLately, ProfileSettings } from "./ProfileSettings";
import { RulesSettings } from "./RulesSettings";
import { SectionedBody, type Elsewhere, type Section } from "./Sectioned";
import { AboutSettings, ComputerSettings, HomeSettings, NetworkSettings, ResetSettings } from "./SystemSettings";

// The sections a person changes things in, opening on You (ST-1), in four kinds set apart by a gap
// (2027-01-02). How the agents work inside lives in Back office; links to those old sections go there.
const SECTIONS: readonly Section[] = [
  {
    id: "you",
    icon: "you",
    label: "settings.nav.you",
    parts: [
      { id: "profile", title: "settings.section.profile", find: ["profile.name", "profile.role", "profile.tone", "profile.signature", "profile.vips", "profile.about", "me.names", "me.addresses", "me.ids", "me.notYou"], content: () => <ProfileSettings /> },
      { id: "me", title: "me.named.title", content: () => <NamedLately /> },
    ],
  },
  {
    id: "general",
    icon: "general",
    label: "settings.nav.general",
    parts: [
      { id: "appearance", title: "settings.appearance.title", find: ["settings.theme", "settings.accent", "settings.font", "settings.letterFont", "appearance.islandWords", "settings.density", "settings.textSize"], content: () => <AppearanceSettings /> },
      { id: "preferences", title: "settings.section.preferences", find: ["preferences.screen", "preferences.date", "preferences.images", "preferences.time"], content: () => <PreferencesSettings /> },
      { id: "notifications", title: "notifications.title", find: ["quiet.enabled", "notifications.browser", "notifications.tokenAlerts"], content: () => <NotificationSettings /> },
      { id: "quick-ask", title: "quick.settings.title", find: ["quick.settings.enabled", "quick.settings.shortcut", "quick.settings.selection"], content: () => <QuickAskSettings /> },
      { id: "keyboard", title: "keyboard.title", find: ["shortcuts.show"], content: () => <KeyboardSettings /> },
    ],
  },
  {
    id: "mail",
    icon: "mail",
    gap: true,
    label: "settings.nav.mail",
    parts: [
      { id: "connectors", title: "accounts.title", find: ["nav.connectors"], content: () => <ConnectorsContent /> },
      { id: "folders", title: "nav.categories", also: ["categories"], content: () => <FoldersScreen /> },
      { id: "rules", title: "settings.section.rules", content: () => <RulesSettings /> },
      { id: "send-checks", title: "checks.title", find: ["checks.external", "checks.attachment", "checks.undo"], content: () => <SendCheckSettingsCard /> },
    ],
    tabs: [
      { id: "account", label: "settings.mail.account", parts: ["connectors"] },
      { id: "folders", label: "settings.mail.folders", parts: ["folders", "rules"] },
      { id: "sending", label: "settings.mail.sending", parts: ["send-checks"] },
    ],
  },
  {
    id: "messenger",
    icon: "messenger",
    label: "settings.nav.messenger",
    parts: [{ id: "messenger", title: "messenger.title", find: ["rooms.posty.messaged", "rooms.posty.tagged", "messenger.ownRooms"], content: () => <MessengerSettings /> }],
  },
  {
    id: "permissions",
    icon: "permissions",
    gap: true,
    label: "settings.nav.permissions",
    parts: [{ id: "permissions", title: "permissions.title", find: ["permissions.everything", "permissions.full", "permissions.folders.title"], content: () => <PermissionsSettings /> }],
  },
  {
    id: "privacy",
    icon: "privacy",
    label: "settings.nav.privacy",
    parts: [{ id: "guard", title: "guard.title", content: () => <GuardSettings /> }],
  },
  {
    id: "models",
    icon: "models",
    label: "settings.nav.models",
    parts: [
      { id: "models", title: "settings.models.title", content: () => <ModelSettings /> },
      { id: "local-models", title: "semantic.title", find: ["semantic.choose"], content: () => <LocalModelSettings /> },
    ],
  },
  {
    id: "computer",
    icon: "computer",
    gap: true,
    label: "settings.nav.computer",
    parts: [
      { id: "about-app", title: "settings.section.about", also: ["about"], find: ["settings.about.version", "desktop.checkAgain"], content: () => <AboutSettings /> },
      { id: "home", title: "settings.section.home", content: () => <HomeSettings /> },
      { id: "startup", title: "settings.computer.title", find: ["settings.computer.startup"], content: () => <ComputerSettings /> },
      { id: "network", title: "settings.section.network", content: () => <NetworkSettings /> },
      { id: "reset", title: "reset.title", content: () => <ResetSettings /> },
    ],
  },
];

// What moved to another page: old links still get there.
const MOVED: Readonly<Record<string, string>> = { ...Object.fromEntries(["usage", "resources", "developer"].map((id) => [id, `/backoffice?section=${id}`])), learning: "/agent/schedules/built-in/night-shift", "mail-agent": "/agent/mail?tab=settings", agents: "/agents", context: "/agents?tab=thinking" };

// Found by Settings' search though its switches are on the routine's own page.
const ELSEWHERE: readonly Elsewhere[] = [{ id: "learning", title: "settings.search.overnight", where: "nav.schedules", find: ["nightShift.corrections", "nightShift.habits", "nightShift.drafts", "nightShift.tidy"] }];

function SettingsBody({ overPage = false, opening }: { overPage?: boolean; opening?: string }) {
  return <SectionedBody plain elsewhere={ELSEWHERE} sections={SECTIONS} base="/settings" label={t("settings.title")} moved={MOVED} overPage={overPage} {...(opening ? { opening } : {})} />;
}

/** `opening`: the part an old address opens, such as Connectors at /connectors. */
export function SettingsLayout({ opening }: { opening?: string } = {}) {
  return (
    <Page wide label={t("settings.title")}>
      <PageHeader title={t("settings.title")} />
      <SettingsBody {...(opening ? { opening } : {})} />
    </Page>
  );
}

/** Settings as a frosted panel over whatever you were doing. Closing goes back to it. */
export function SettingsModal() {
  const router = useRouter();
  return (
    <Dialog title={t("settings.title")} shape="glass" bare open onOpenChange={(open) => (open ? null : router.back())}>
      <SettingsBody overPage />
    </Dialog>
  );
}

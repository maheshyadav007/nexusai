"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { desktopApi } from "@/ui/client/desktop";
import { useProfile } from "@/ui/client/onboarding";
import { useSettings, useUpdateSettings } from "@/ui/client/settings";
import { useDiagnostics } from "@/ui/client/system";
import appConfig from "@/app.config.json";
import { THEMES } from "@/ui/theme/generated/theme-list";
import { Avatar, initialsOf } from "@/ui/primitives/Avatar";
import { Button } from "@/ui/primitives/Button";
import { Menu, type MenuItem } from "@/ui/primitives/Menu";
import { useToast } from "@/ui/primitives/Toast";
import { Icon } from "@/ui/icons";
import { t } from "@/ui/strings";

export function AppMenu({ collapsed }: { collapsed: boolean }) {
  const router = useRouter(); const toast = useToast();
  const profile = useProfile();
  const name = profile.data?.name?.trim() || t("nav.userFallback");
  const label = t("nav.accountMenu", { name });
  const triggerLabel = t("nav.accountMenu", { name: `${initialsOf(name)} ${name}` });
  const [desktop, setDesktop] = useState(false);
  const [mac, setMac] = useState(false);
  const [systemDark, setSystemDark] = useState(false);
  useEffect(() => {
    setDesktop(Boolean(desktopApi()));
    setMac(/Mac/i.test(navigator.platform));
    setSystemDark(window.matchMedia("(prefers-color-scheme: dark)").matches);
  }, []);
  const settings = useSettings();
  const update = useUpdateSettings();
  const version = useDiagnostics().data?.version;
  // Dark when the chosen theme is a dark one, or when it follows a system that's dark now.
  const chosen = settings.data?.theme;
  const dark = chosen === "system" ? systemDark : THEMES.find((theme) => theme.id === chosen)?.mode === "dark";
  const run = (action: "restart" | "quit") => void desktopApi()?.action(action).catch(() => toast({ title: t("desktop.actionFailed") }));
  const closeTab = () => {
    window.close();
    // Browsers may only allow scripts to close tabs that a script opened.
    setTimeout(() => toast({ title: t("web.closeHint") }), 200);
  };
  // Settings first, then what's behind it, help, the version, and the one look most people change
  // (2026-12 look). No sign out: the app is the person's own, on their computer.
  const items: MenuItem[] = [
    { id: "settings", label: t("settings.title"), icon: "settings", hint: t(mac ? "shortcuts.cmd" : "shortcuts.ctrl") + " ,", onSelect: () => router.push("/settings") },
    { id: "backoffice", label: t("nav.backOffice"), icon: "cockpit", onSelect: () => router.push("/backoffice") },
    { id: "help", label: t("nav.help"), icon: "help", onSelect: () => router.push("/help") },
    { id: "about", label: t("nav.about"), icon: "info", ...(version ? { hint: version } : {}), onSelect: () => router.push("/settings?section=about") },
    { id: "dark", label: t("nav.darkMode"), icon: "darkMode", checked: dark, divider: true, onSelect: () => update.mutate({ theme: appConfig.systemThemes[dark ? "light" : "dark"] }) },
    ...(desktop ? [
      { id: "restart", label: t("desktop.restart"), icon: "retry" as const, divider: true, onSelect: () => run("restart") },
      { id: "quit", label: t("desktop.quit"), icon: "close" as const, onSelect: () => run("quit") },
    ] : [
      { id: "reload", label: t("web.reload"), icon: "retry" as const, divider: true, onSelect: () => window.location.reload() },
      { id: "close", label: t("web.close"), icon: "close" as const, onSelect: closeTab },
    ]),
  ];
  return <Menu side="top" variant="account" label={label} items={items} trigger={
    <Button variant="quiet" data-testid="account-menu-trigger" className={`account-trigger w-full min-w-0 ${collapsed ? "justify-center px-0" : "justify-start !gap-3 !px-2 !text-xs"}`} aria-label={triggerLabel}>
      <span aria-hidden className="flex w-4 shrink-0 justify-center"><Avatar name={name} size="sm" /></span>{" "}
      {collapsed ? null : <><span className="min-w-0 flex-1 truncate text-left">{name}</span><Icon name="chevronDown" className="account-chevron h-3 w-3 shrink-0 rotate-180 text-ink-muted transition-transform duration-fast" /></>}
    </Button>
  } />;
}

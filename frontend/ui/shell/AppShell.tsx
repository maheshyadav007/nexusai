import type { ReactNode } from "react";
import { ErrorBoundary } from "@/ui/primitives/ErrorBoundary";
import { t } from "@/ui/strings";
import type { Job } from "@/ui/client/contracts.generated";
import { BrowserAlerts } from "./BrowserAlerts";
import { NavSidebar } from "./NavSidebar";
import { SidebarProvider } from "./sidebarState";
import { TopBar } from "./TopBar";
import { SidebarButtons } from "./WindowNav";
import { ShellColumns } from "./ShellColumns";

export function AppShell({ jobs, counts, room, search, waiting, notifications, problems, setup, today, children }: { problems?: ReactNode; today?: ReactNode; room?: ReactNode; search?: ReactNode; waiting?: ReactNode; notifications?: ReactNode; setup?: ReactNode; jobs?: readonly Job[]; counts?: Readonly<Record<string, number>>; children: ReactNode }) {
  return (
    <SidebarProvider>
    <div className="app-shell desk flex flex-col overflow-hidden">
      <a href="#main" className="focus-ring sr-only rounded-md bg-surface-raised p-2 text-md text-ink-primary focus:not-sr-only focus:absolute focus:z-float">
        {t("nav.skip")}
      </a>
      <BrowserAlerts />
      {/* One bar across the whole window, then three equal columns under it, split by thin lines:
          the sidebar, the page and the chat (2026-12-25). */}
      <TopBar waiting={waiting} notifications={notifications} {...(problems ? { problems } : {})} {...(jobs ? { jobs } : {})} />
      <ShellColumns>
        <SidebarButtons />
        <NavSidebar {...(counts ? { counts } : {})} {...(setup ? { setup } : {})} {...(search ? { search } : {})} {...(today ? { today } : {})} />
        <main id="main" tabIndex={-1} className="min-h-0 min-w-0 flex-1 overflow-y-auto outline-none">
          <ErrorBoundary>{children}</ErrorBoundary>
        </main>
        {room}
      </ShellColumns>
    </div>
    </SidebarProvider>
  );
}

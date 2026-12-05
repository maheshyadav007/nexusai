import type { ReactNode } from "react";
import { ErrorBoundary } from "@/ui/primitives/ErrorBoundary";
import { t } from "@/ui/strings";
import type { Job } from "@/ui/client/contracts.generated";
import { BrowserAlerts } from "./BrowserAlerts";
import { NavSidebar } from "./NavSidebar";
import { SidebarProvider } from "./sidebarState";
import { TopBar } from "./TopBar";

export function AppShell({ jobs, counts, room, search, waiting, notifications, setup, children }: { room?: ReactNode; search?: ReactNode; waiting?: ReactNode; notifications?: ReactNode; setup?: ReactNode; jobs?: readonly Job[]; counts?: Readonly<Record<string, number>>; children: ReactNode }) {
  return (
    <SidebarProvider>
    <div className="app-shell desk flex overflow-hidden">
      <a href="#main" className="focus-ring sr-only rounded-md bg-surface-raised p-2 text-md text-ink-primary focus:not-sr-only focus:absolute focus:z-float">
        {t("nav.skip")}
      </a>
      <BrowserAlerts />
      <NavSidebar {...(counts ? { counts } : {})} {...(setup ? { setup } : {})} {...(search ? { search } : {})} />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar waiting={waiting} notifications={notifications} {...(jobs ? { jobs } : {})} />
        {/* The chat panel's room is beside the page, not beside the top bar, so the top bar keeps
            the full width and its notices stay at the top right. */}
        <div className="flex min-h-0 flex-1">
          <main id="main" tabIndex={-1} className="sheet sheet-edge min-h-0 min-w-0 flex-1 overflow-y-auto outline-none">
            <ErrorBoundary>{children}</ErrorBoundary>
          </main>
          {room}
        </div>
      </div>
    </div>
    </SidebarProvider>
  );
}

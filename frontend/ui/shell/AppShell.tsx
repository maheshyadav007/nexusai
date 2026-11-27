import type { ReactNode } from "react";
import { ErrorBoundary } from "@/ui/primitives/ErrorBoundary";
import { t } from "@/ui/strings";
import type { Activity } from "./ActivityIsland";
import { BrowserAlerts } from "./BrowserAlerts";
import { NavSidebar } from "./NavSidebar";
import { TopBar } from "./TopBar";

export function AppShell({ activities, counts, room, search, waiting, setup, children }: { room?: ReactNode; search?: ReactNode; waiting?: ReactNode; setup?: ReactNode; activities?: readonly Activity[]; counts?: Readonly<Record<string, number>>; children: ReactNode }) {
  return (
    <div className="app-shell desk flex overflow-hidden">
      <a href="#main" className="focus-ring sr-only rounded-md bg-surface-raised p-2 text-md text-ink-primary focus:not-sr-only focus:absolute focus:z-float">
        {t("nav.skip")}
      </a>
      <BrowserAlerts />
      <NavSidebar {...(counts ? { counts } : {})} {...(setup ? { setup } : {})} {...(search ? { search } : {})} />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar waiting={waiting} {...(activities ? { activities } : {})} />
        <main id="main" tabIndex={-1} className="sheet mb-3 mr-3 min-h-0 flex-1 overflow-y-auto outline-none">
          <ErrorBoundary>{children}</ErrorBoundary>
        </main>
      </div>
      {room}
    </div>
  );
}

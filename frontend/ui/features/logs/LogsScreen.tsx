"use client";

import { EventInspector } from "@/ui/features/inspector/EventInspector";
import { Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Tabs } from "@/ui/primitives/Tabs";
import { t } from "@/ui/strings";
import { LogViewer } from "./LogViewer";

export function LogsScreen() {
  return (
    <Page wide label={t("nav.logs")}>
      <PageHeader title={t("nav.logs")} />
      <Tabs
        label={t("nav.logs")}
        tabs={[
          { value: "logs", label: t("logs.tab.logs"), content: <LogViewer /> },
          { value: "events", label: t("logs.tab.events"), content: <EventInspector /> },
        ]}
      />
    </Page>
  );
}

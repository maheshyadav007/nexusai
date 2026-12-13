"use client";

import { useSearchParams } from "next/navigation";
import { MemoryTable } from "./MemoryTable";
import { Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { t } from "@/ui/strings";

export function MemoryScreen() {
  const params = useSearchParams();
  const filters = { ...(params.get("agent") ? { agent: params.get("agent") ?? "" } : {}), ...(params.get("who") ? { who: params.get("who") ?? "" } : {}) };
  return (
    <Page wide label={t("nav.memory")}>
      <PageHeader title={t("nav.memory")} />
      <MemoryTable initial={filters} />
    </Page>
  );
}

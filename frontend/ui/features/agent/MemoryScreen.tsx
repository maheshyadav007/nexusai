"use client";

import { useSearchParams } from "next/navigation";
import { MemoryTable } from "./MemoryTable";
import { Page } from "@/ui/primitives/Page";
import { t } from "@/ui/strings";

export function MemoryScreen() {
  const params = useSearchParams();
  const filters = { ...(params.get("agent") ? { agent: params.get("agent") ?? "" } : {}), ...(params.get("who") ? { who: params.get("who") ?? "" } : {}) };
  return (
    <Page workspace label={t("nav.memory")}>
      <MemoryTable initial={filters} title={t("nav.memory")} />
    </Page>
  );
}

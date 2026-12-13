import { redirect } from "next/navigation";
import { Suspense } from "react";
import { BackOffice } from "@/ui/features/settings/BackOffice";

export default async function Page({ searchParams }: { searchParams: Promise<{ section?: string; tab?: string }> }) {
  const { section, tab } = await searchParams;
  // Agents moved to Posty › Agents (2026-12-13); old links, with their tab, still get there.
  if (section === "agents") redirect(`/agents${tab ? `?tab=${encodeURIComponent(tab)}` : ""}`);
  return (
    <Suspense>
      <BackOffice />
    </Suspense>
  );
}

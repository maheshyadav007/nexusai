import { redirect } from "next/navigation";

// Moved to Posty › Agents (2026-12-13); old links, with their tab, still get there.
export default async function Page({ searchParams }: { searchParams: Promise<{ tab?: string }> }) {
  const { tab } = await searchParams;
  redirect(`/agents${tab ? `?tab=${encodeURIComponent(tab)}` : ""}`);
}

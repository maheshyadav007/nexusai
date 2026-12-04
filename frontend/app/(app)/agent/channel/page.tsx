import { redirect } from "next/navigation";

// Moved to Back office in the 2026-12 look; old links, with their tab, still get there.
export default async function Page({ searchParams }: { searchParams: Promise<{ tab?: string }> }) {
  const { tab } = await searchParams;
  redirect(`/backoffice?section=channel${tab ? `&tab=${encodeURIComponent(tab)}` : ""}`);
}

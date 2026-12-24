import { notFound, redirect } from "next/navigation";
import { Suspense } from "react";
import { DocumentsScreen, HomeScreen } from "@/ui/features/documents/DocumentsScreen";

// Addresses from before uploads and mail were one list.
const MOVED: Readonly<Record<string, string>> = { uploaded: "/documents/all?only=upload", "from-email": "/documents/all?only=email" };

export default async function Page({ params }: { params: Promise<{ view: string }> }) {
  const { view } = await params;
  const moved = MOVED[view];
  if (moved) redirect(moved);
  if (view === "home") return <HomeScreen />;
  if (view !== "all") notFound();
  return (
    <Suspense>
      <DocumentsScreen />
    </Suspense>
  );
}

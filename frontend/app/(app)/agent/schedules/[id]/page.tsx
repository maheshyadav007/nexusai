import { notFound } from "next/navigation";
import { RoutinePage } from "@/ui/features/agent/RoutinePage";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const routine = Number(id);
  if (!Number.isInteger(routine) || routine <= 0) notFound();
  return <RoutinePage id={routine} />;
}

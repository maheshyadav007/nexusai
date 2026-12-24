import { notFound } from "next/navigation";
import { WakeUpPage } from "@/ui/features/agent/WakeUpPage";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const routine = Number(id);
  if (!Number.isInteger(routine) || routine <= 0) notFound();
  return <WakeUpPage id={routine} />;
}

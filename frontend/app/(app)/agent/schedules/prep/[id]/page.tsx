import { notFound } from "next/navigation";
import { PrepPage } from "@/ui/features/agent/routines/PrepPage";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const routine = Number(id);
  if (!Number.isInteger(routine) || routine <= 0) notFound();
  return <PrepPage id={routine} />;
}

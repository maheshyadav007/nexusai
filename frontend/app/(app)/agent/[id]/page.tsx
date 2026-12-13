import { AgentFullPage } from "@/ui/features/agent/AgentFullPage";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <AgentFullPage id={decodeURIComponent(id)} />;
}

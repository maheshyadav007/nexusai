import { RunScreen } from "@/ui/features/agent/RunScreen";

export default async function Page({ params }: { params: Promise<{ turn: string }> }) {
  const { turn } = await params;
  return <RunScreen turn={Number(turn)} />;
}

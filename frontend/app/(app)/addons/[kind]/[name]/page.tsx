import { notFound } from "next/navigation";
import { OutsideAgentPage } from "@/ui/features/addons/OutsideAgentPage";
import { IntegrationPage, type IntegrationKind } from "@/ui/features/addons/IntegrationPage";

const KINDS: readonly string[] = ["plugin", "connector", "skill", "builtin"];

export default async function Page({ params }: { params: Promise<{ kind: string; name: string }> }) {
  const { kind, name } = await params;
  if (kind === "agent") return <OutsideAgentPage id={Number(name)} />;
  if (!KINDS.includes(kind)) notFound();
  return <IntegrationPage kind={kind as IntegrationKind} name={decodeURIComponent(name)} />;
}

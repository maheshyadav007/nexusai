import { notFound } from "next/navigation";
import { IntegrationPage, type IntegrationKind } from "@/ui/features/addons/IntegrationPage";

const KINDS: readonly string[] = ["plugin", "connector", "skill", "builtin"];

export default async function Page({ params }: { params: Promise<{ kind: string; name: string }> }) {
  const { kind, name } = await params;
  if (!KINDS.includes(kind)) notFound();
  return <IntegrationPage kind={kind as IntegrationKind} name={decodeURIComponent(name)} />;
}

import { BuiltInPage } from "@/ui/features/agent/routines/BuiltInPage";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  return <BuiltInPage id={(await params).id} />;
}

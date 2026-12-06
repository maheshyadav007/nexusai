import { OpenRoom } from "@/ui/features/messages/OpenRoom";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <OpenRoom key={id} id={Number(id)} />;
}

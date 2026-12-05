import { RoomScreen } from "@/ui/features/messages/RoomScreen";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <RoomScreen key={id} id={Number(id)} />;
}

"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useOpenRoomSession } from "@/ui/client/messages";
import { fullChatPath } from "@/ui/features/assistant/newChat";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t } from "@/ui/strings";

/** A link to a room (from a notification) opens the room's chat: the room is a chat, with the
 *  people in it and Posty. */
export function OpenRoom({ id }: { id: number }) {
  const open = useOpenRoomSession();
  const router = useRouter();
  const { mutate } = open;
  useEffect(() => {
    if (id > 0) mutate(id, { onSuccess: (found) => router.replace(fullChatPath(found.session)) });
  }, [id, mutate, router]);
  return open.isError ? <ErrorState title={t("rooms.error")} onRetry={() => mutate(id)} /> : <Skeleton className="h-6 w-full" />;
}

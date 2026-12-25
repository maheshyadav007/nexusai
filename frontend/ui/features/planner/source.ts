import type { Todo } from "@/ui/client/todos";
import { t } from "@/ui/strings";
import { whoWords } from "./WhoPicker";

export type Under = "day" | "room" | "person";

/** Where it's from: the person and the room, or the mail. Under a pinned room the room is already
 *  said, and under a pinned person the person is. */
export function sourceOf({ row }: Todo, under: Under) {
  const room = row.room && row.room_name ? row.room_name : "";
  const person = row.asked_by ?? "";
  if (under === "room") return person ? ({ icon: "person", words: person } as const) : null;
  if (under === "person") return room ? ({ icon: "roomGroup", words: room } as const) : row.source_ref ? ({ icon: "fromEmail", words: t("todo.mail") } as const) : null;
  if (room) return { icon: "roomGroup", words: whoWords({ person, room: { id: 0, name: room } }) } as const;
  if (row.source_ref) return { icon: "fromEmail", words: person || t("todo.mail") } as const;
  return person ? ({ icon: "person", words: person } as const) : null;
}

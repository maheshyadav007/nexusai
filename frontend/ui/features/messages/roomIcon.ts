import type { IconName } from "@/ui/icons";
import type { RoomRow } from "@/ui/client/contracts.generated";

/** A DM shows the person; a group, people; a channel or announcements, a speaker. */
export function roomIcon(kind: RoomRow["kind"]): IconName | undefined {
  return kind === "direct" ? undefined : kind === "group" ? "roomGroup" : kind === "bot" ? "bot" : "roomChannel";
}

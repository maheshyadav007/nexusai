import type { NightRun } from "@/ui/client/contracts.generated";
import { t } from "@/ui/strings";

/** How a night went, in a word or two: "Learned 2", "Nothing to read", "Failed". */
export function nightWord(night: NightRun): string {
  if (night.state === "failed") return t("routines.state.failed");
  if (night.state === "running") return t("routines.state.running");
  if (night.state === "paused") return t("routines.run.pending");
  const notes = night.notes ?? [];
  const learned = notes.filter((note) => !note.suggested).length;
  if (learned) return t("routines.night.learned", { count: learned });
  if (notes.length) return t("routines.night.suggested", { count: notes.length });
  return t(night.read ? "routine.result.nothing_new" : "routines.night.nothing");
}

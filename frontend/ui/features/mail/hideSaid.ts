import type { HiddenFromAi } from "@/ui/client/contracts.generated";
import { t, tn } from "@/ui/strings";

// Kept private's own place, when mail goes to the group and no folder in it.
export const KEPT_OWN = "Automated";

/** What hiding or letting in really did: how many moved, and what couldn't and why. When nothing
 *  could move, it says that and never that it's done. */
export function hideSaid(result: HiddenFromAi, name: string, done: string): { title: string; description?: string; tone?: "danger" } {
  const stayed = result.stayed ?? [];
  const place = (folder: string | null | undefined) => (folder === KEPT_OWN ? t("nav.home.kept") : folder || t("hide.noFolder"));
  const why = stayed.map((item) => tn(`hide.stayed.${item.why}`, item.conversations, { folder: place(item.folder) }));
  if (stayed.length && !result.emails) return { title: t("hide.cant", { name }), description: why.join(". "), tone: "danger" };
  const lines = [...(result.emails ? [tn("hide.moved", result.emails)] : []), ...why];
  return { title: done, ...(lines.length ? { description: lines.join(". ") } : {}) };
}

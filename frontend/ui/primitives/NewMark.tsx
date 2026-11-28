import { t } from "@/ui/strings";

/** Something new to read: news, not a question, so a dot and a word, never the filled count
 *  that means something waits on the person. `chip` sets it on a shaded ground, for the pill. */
export function NewMark({ count, chip = false }: { count?: number; chip?: boolean }) {
  return (
    <span className={`inline-flex shrink-0 items-center gap-1 text-sm tabular-nums text-ink-secondary ${chip ? "rounded-full bg-surface-sunken px-2" : ""}`}>
      <span aria-hidden className="inline-block h-2 w-2 rounded-full bg-accent-default" />
      {count === undefined ? t("newMark.new") : t("newMark.count", { count })}
    </span>
  );
}

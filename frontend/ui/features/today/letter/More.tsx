import { Fold } from "@/ui/primitives/Section";
import { t } from "@/ui/strings";

/** "5 more" under a list, in line with its words. */
export function More({ open, count, onToggle, className = "" }: { open: boolean; count: number; onToggle: () => void; className?: string }) {
  return <div className={className}><Fold open={open} onToggle={onToggle}>{open ? t("today.less") : t("today.more", { count })}</Fold></div>;
}

"use client";

import Link from "next/link";
import { useCockpit } from "@/ui/client/work";
import { Icon } from "@/ui/icons";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { TOP_ITEM } from "@/ui/primitives/topItem";
import { t, tn } from "@/ui/strings";

/** Something of the app's own that stopped working, in the top bar with the way to fix it
 *  (2026-12-25: it was a red strip on Today). Nothing wrong, nothing shown. */
export function ProblemMenu() {
  const problems = (useCockpit().data?.health ?? []).filter((item) => item.state === "problem");
  if (!problems.length) return null;
  return (
    <Popover
      label={t("problems.title")}
      trigger={
        <Pressable data-testid="problems" aria-label={tn("problems.count", problems.length)} className={TOP_ITEM}>
          <Icon name="error" className="h-4 w-4 shrink-0 text-status-danger" />
          <span className="text-sm font-medium tabular-nums text-status-danger">{problems.length}</span>
        </Pressable>
      }
    >
      <ul className="flex flex-col gap-3">
        {problems.map((item) => (
          <li key={item.id} data-testid="problem" className="flex items-start gap-3">
            <span className="flex min-w-0 flex-1 flex-col">
              <span className="text-md font-medium text-ink-primary">{item.label}</span>
              <span className="text-sm text-ink-secondary">{item.detail}</span>
            </span>
            <Link href={item.link ?? "/backoffice?section=overview"} className="focus-ring shrink-0 rounded-sm text-md font-medium text-status-danger underline underline-offset-2">{t("today.problem.fix")}</Link>
          </li>
        ))}
      </ul>
    </Popover>
  );
}

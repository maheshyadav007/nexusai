"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useId } from "react";
import { BarIcon } from "@/ui/icons";
import { ActiveMark } from "@/ui/primitives/Motion";
import { NAV_ACTIVE, navRowState } from "@/ui/primitives/navRow";
import { t } from "@/ui/strings";
import { useNeeds } from "./useNeeds";

/** Today in the sidebar, two rows tall, with how many things need the person (2026-12-25): it's
 *  where a day starts. The link is called Today; the number is its description. */
export function TodayRow() {
  const active = usePathname() === "/today";
  const { count, ready } = useNeeds();
  const about = useId();
  const said = ready && count > 0;
  return (
    <Link href="/today" aria-current={active ? "page" : undefined} {...(said ? { "aria-describedby": about } : {})} data-testid="today-row" className={`focus-ring press press-text relative flex h-rail items-center gap-3 rounded-sm px-2 text-ink-primary transition-colors duration-fast ${navRowState(active)}`}>
      {active ? <ActiveMark group="nav-active" className={NAV_ACTIVE} /> : null}
      <span className={`today-glyph relative flex shrink-0 ${active ? "" : "text-ink-secondary"}`}><BarIcon name="today" filled={active} /></span>
      <span className="relative flex min-w-0 flex-1 flex-col">
        <span className="font-serif text-xl font-normal">{t("nav.today")}</span>
        {said ? <span aria-hidden className="truncate text-xs font-normal text-ink-muted">{t("nav.today.needs", { count })}</span> : null}
      </span>
      {said ? <span id={about} hidden>{t("nav.today.needs", { count })}</span> : null}
    </Link>
  );
}

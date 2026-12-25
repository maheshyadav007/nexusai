"use client";

import Link from "next/link";
import { useId, type ReactNode } from "react";
import { BarIcon, Icon, type IconName } from "@/ui/icons";
import { ActiveMark, CountPop } from "@/ui/primitives/Motion";
import { clickTogglesFold, NAV_ACTIVE, NAV_ROW, navRowState } from "@/ui/primitives/navRow";
import { Tooltip } from "@/ui/primitives/Tooltip";
import { t } from "@/ui/strings";

/** Whether the AI reads what's in a folder. Its icon wears the accent when it does. */
export type FolderTone = "ai" | "partly" | "kept" | "label";

// Quiet icons, as every row's (2026-12 look); the word beside it says the rest.
const TONE_ICON: Record<FolderTone, string> = { ai: "text-ink-secondary", partly: "text-ink-secondary", kept: "text-ink-secondary", label: "text-ink-faint" };
const TONE_TEXT = { ai: "nav.folder.tone.ai", partly: "nav.folder.tone.partly", kept: "nav.folder.tone.kept", label: "nav.folder.tone.label" } as const;

// Each level sets its icon under the label above it (row padding, icon and gap). Deeper ones stay at the last step.
const INDENT = ["", "pl-6", "pl-7", "pl-7"] as const;

/** One folder in the sidebar: every kind looks the same, and only its icon's color says whether
 *  the AI reads it. A folder holding others folds them with the arrow at its end. */
export function FolderLink({ href, icon, tone, label, unread, active, depth = 0, fold, detail, menu = (link) => link, opens = false }: {
  href: string;
  icon: IconName;
  tone: FolderTone;
  label: string;
  unread?: number;
  active: boolean;
  depth?: number;
  fold?: { open: boolean; toggle: () => void };
  /** More said about it, such as how it's filed. */
  detail?: string;
  /** Wraps the link, such as in its right-click menu. */
  menu?: (link: ReactNode) => ReactNode;
  /** Its folders open in a menu beside it: a small arrow says so. */
  opens?: boolean;
}) {
  const id = useId();
  const about = t(TONE_TEXT[tone]);
  // A folder holding others is one row: clicking it opens the folder and unfolds it; clicking it
  // again while it's open folds it. The arrow sits inside the row and shows which way it is.
  const onClick = fold ? () => { if (clickTogglesFold(active, fold.open)) fold.toggle(); } : undefined;
  return (
    <div className="flex items-center">
      {/* Named by its visible label; what kind of folder it is, and its unread count, are described. */}
      <span id={`${id}-about`} hidden>{detail ? `${about}. ${detail}` : about}</span>
      {unread ? <span id={`${id}-new`} hidden>{t("nav.count.quiet", { count: unread })}</span> : null}
      {menu(<Link
        href={href}
        aria-current={active ? "page" : undefined}
        aria-describedby={[`${id}-about`, ...(unread ? [`${id}-new`] : [])].join(" ")}
        {...(fold ? { "aria-expanded": fold.open, onClick } : {})}
        className={`group/nav ${NAV_ROW} ${navRowState(active)} min-w-0 flex-1 ${INDENT[Math.min(depth, INDENT.length - 1)]}`}
      >
        {active ? <ActiveMark group="nav-active" className={NAV_ACTIVE} /> : null}
        <Tooltip content={about} side="right">
          <span aria-hidden className={`relative flex shrink-0 ${TONE_ICON[tone]}`}>{opens ? <BarIcon name={icon} filled={active} /> : <Icon name={icon} filled={active} />}</span>
        </Tooltip>
        <span className="relative min-w-0 flex-1 truncate">{label}</span>
        {unread ? <span aria-hidden className={`relative ${opens ? "transition-opacity duration-fast group-hover/nav:opacity-0 group-focus-visible/nav:opacity-0" : ""}`}><CountPop value={unread} className="text-xs text-ink-muted" /></span> : null}
        {fold ? <Icon name="chevronDown" aria-hidden className={`relative h-3 w-3 shrink-0 text-ink-muted transition-transform duration-fast ${fold.open ? "" : "-rotate-90"}`} /> : null}
        {/* The arrow takes the count's place. The count's own fade is a style of its own, so what hides
            it is the box around it: hidden on itself, it stayed and the two lay over each other. */}
        {opens ? <Icon name="chevronRight" className="absolute right-2 h-3 w-3 text-ink-muted opacity-0 transition-opacity duration-fast group-hover/nav:opacity-100 group-focus-visible/nav:opacity-100" /> : null}
      </Link>)}
    </div>
  );
}

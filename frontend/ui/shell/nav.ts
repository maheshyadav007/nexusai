import type { IconName } from "@/ui/icons";
import type { StringKey } from "@/ui/strings";
import nav from "./nav.json";

export interface NavItem {
  id: string;
  label: StringKey;
  icon: IconName;
  href: string;
  /** Rarely needed, so it waits folded under More. */
  more?: boolean;
  /** For building and checking the app: shown only with developer options on. */
  developer?: boolean;
}

export interface NavSection {
  id: string;
  label: StringKey;
  /** Some read better as a plain run of rows, like mail. */
  heading: boolean;
  items: NavItem[];
}

interface RawItem {
  id: string;
  labelKey: string;
  icon: string;
  href: string;
  more?: boolean;
  developer?: boolean;
}

const item = (raw: RawItem): NavItem => ({ id: raw.id, label: raw.labelKey as StringKey, icon: raw.icon as IconName, href: raw.href, ...(raw.more ? { more: true } : {}), ...(raw.developer ? { developer: true } : {}) });

export const NAV_TOP: NavItem[] = nav.top.map((raw) => item(raw));
export const NAV_SECTIONS: NavSection[] = nav.sections.map((section) => ({
  id: section.id,
  label: section.labelKey as StringKey,
  heading: section.heading,
  items: section.items.map((raw) => item(raw)),
}));
export const NAV_BOTTOM: NavItem[] = nav.bottom.map((raw) => item(raw));
/** Integrations: one row of its own at the foot of the sidebar, above the account. */
export const NAV_INTEGRATIONS: NavItem = item(nav.integrations);

const ALL = [...NAV_TOP, ...NAV_SECTIONS.flatMap((section) => section.items), NAV_INTEGRATIONS, ...NAV_BOTTOM];

export const findNavItem = (pathname: string): NavItem | undefined => ALL.find((entry) => pathname === entry.href || pathname.startsWith(`${entry.href}/`));

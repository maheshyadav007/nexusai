import type { IconName } from "../icons";

export interface MenuItem {
  id: string;
  label: string;
  icon?: IconName;
  danger?: boolean;
  disabled?: boolean;
  /** A line above it, setting it apart from what comes before. */
  divider?: boolean;
  /** A list of its own, opening beside it, such as which matter to merge with. */
  items?: readonly MenuItem[];
  /** On or off. With icons, a check after the words; without, a box before them, and the
   *  menu stays open so several can be ticked. */
  checked?: boolean;
  /** One of a few, side by side under the label: the Segmented switch, as menu rows. */
  segment?: { value: string; options: readonly { value: string; label: string }[]; onChange: (value: string) => void };
  /** A small title over the lines that follow, not something to choose. */
  heading?: boolean;
  /** Quiet words at the end of the line: its shortcut, or a version. */
  hint?: string;
  /** It puts the cursor somewhere, so it runs once a right-click menu is gone and gave focus back. */
  takesFocus?: boolean;
  onSelect?: () => void;
}

/** Icons in a menu are all or nothing: if any line lacks one, none of them show. */
export function menuHasIcons(items: readonly MenuItem[]): boolean {
  const lines = items.filter((item) => !item.heading && !item.segment);
  return lines.length > 0 && lines.every((item) => item.icon);
}


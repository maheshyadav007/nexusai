import { Icon, type IconName } from "@/ui/icons";

export const initialsOf = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");

// A soft tint of one of the theme's five people inks, picked from the name: the same name always gets the same one.
const TINTS = ["bg-chat-one/15 text-chat-one", "bg-chat-two/15 text-chat-two", "bg-chat-three/15 text-chat-three", "bg-chat-four/15 text-chat-four", "bg-chat-five/15 text-chat-five"] as const;

export const tintOf = (name: string) => {
  let hash = 0;
  for (const char of name.trim().toLowerCase()) hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
  return TINTS[hash % TINTS.length] as string;
};

// Small ones use the sans so the letters stay solid; the large one, on the profile card, the serif.
const SIZES = { sm: "h-5 w-5 text-xs font-medium", md: "h-6 w-6 text-sm font-medium", lg: "h-rail w-rail font-serif text-title" } as const;

const ICON_SIZES = { sm: "h-3 w-3", md: "h-3 w-3", lg: "h-5 w-5" } as const;

/** A person by their initials; a group, channel or bot by `icon`, on a neutral disc. */
export function Avatar({ name, size = "sm", icon }: { name: string; size?: keyof typeof SIZES; icon?: IconName }) {
  return (
    <span role="img" aria-label={name} className={`inline-flex shrink-0 items-center justify-center rounded-full ${SIZES[size]} ${icon ? "bg-surface-sunken text-ink-secondary" : tintOf(name)}`}>
      {icon ? <Icon name={icon} className={ICON_SIZES[size]} /> : initialsOf(name)}
    </span>
  );
}

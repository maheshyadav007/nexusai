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

export function Avatar({ name, size = "sm" }: { name: string; size?: keyof typeof SIZES }) {
  return (
    <span role="img" aria-label={name} className={`inline-flex shrink-0 items-center justify-center rounded-full ${SIZES[size]} ${tintOf(name)}`}>
      {initialsOf(name)}
    </span>
  );
}

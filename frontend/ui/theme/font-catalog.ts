/**
 * The fonts a theme can choose from, by role. To add one, list it here and load it
 * in fonts.ts; the type check fails until both are done. Themes then name it by id.
 */
export const FONT_CATALOG = {
  sans: ["inter", "instrument-sans", "space-grotesk", "figtree", "source-sans", "onest"],
  serif: ["instrument-sans", "instrument-serif", "space-grotesk", "newsreader", "fraunces", "source-serif", "literata", "young-serif"],
  mono: ["jetbrains-mono"],
  // Posty's brief, written like a letter: hand-drawn but tidy, or a book's serif.
  letter: ["playpen-sans", "kalam", "newsreader", "shantell-sans", "merienda", "cormorant", "fraunces"],
} as const;

export type FontId = (typeof FONT_CATALOG)[keyof typeof FONT_CATALOG][number];

type Serif = (typeof FONT_CATALOG.serif)[number];
type Sans = (typeof FONT_CATALOG.sans)[number];

/**
 * The pairs a person picks in Appearance. Headings and Posty's brief use the serif; everything
 * read and clicked uses the sans. `soft` sets Fraunces' rounded axis.
 */
export const FONT_PAIRS = {
  soft: { serif: "fraunces", sans: "figtree", soft: true },
  bookish: { serif: "newsreader", sans: "inter", soft: false },
  crisp: { serif: "space-grotesk", sans: "inter", soft: false },
  plain: { serif: "source-serif", sans: "source-sans", soft: false },
  reading: { serif: "literata", sans: "figtree", soft: false },
  warm: { serif: "young-serif", sans: "onest", soft: false },
  one: { serif: "instrument-serif", sans: "instrument-sans", soft: false },
} as const satisfies Record<string, { serif: Serif; sans: Sans; soft: boolean }>;

export type FontPair = keyof typeof FONT_PAIRS;

type Letter = (typeof FONT_CATALOG.letter)[number];

/**
 * The fonts a person picks for the brief in Appearance, first is the default (2026-12-05).
 * `italic` sets it slanted; `soft` sets Fraunces' rounded axis.
 */
export const LETTER_FONTS = {
  playpen: { font: "playpen-sans", italic: false, soft: false },
  kalam: { font: "kalam", italic: false, soft: false },
  book: { font: "newsreader", italic: false, soft: false },
  shantell: { font: "shantell-sans", italic: false, soft: false },
  merienda: { font: "merienda", italic: false, soft: false },
  cormorant: { font: "cormorant", italic: true, soft: false },
  fraunces: { font: "fraunces", italic: true, soft: true },
} as const satisfies Record<string, { font: Letter; italic: boolean; soft: boolean }>;

export type LetterFont = keyof typeof LETTER_FONTS;

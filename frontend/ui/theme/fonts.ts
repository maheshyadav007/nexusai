import { Figtree, Fraunces, Instrument_Sans, Instrument_Serif, Inter, JetBrains_Mono, Literata, Newsreader, Onest, Source_Sans_3, Source_Serif_4, Space_Grotesk, Young_Serif } from "next/font/google";
import type { FontId } from "./font-catalog";

// next/font downloads these at build time and serves them locally,
// so the app never calls Google Fonts at runtime (corporate proxies).
// Each variable must be --font-<catalog id>, because themes resolve fonts by that name.
// preload: false keeps a font the chosen pair doesn't use from slowing the first paint.
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", preload: false });
const instrumentSans = Instrument_Sans({ subsets: ["latin"], variable: "--font-instrument-sans", preload: false });
const spaceGrotesk = Space_Grotesk({ subsets: ["latin"], variable: "--font-space-grotesk", preload: false });
const instrumentSerif = Instrument_Serif({ subsets: ["latin"], weight: "400", style: ["normal", "italic"], variable: "--font-instrument-serif", preload: false });
const jetBrainsMono = JetBrains_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-jetbrains-mono" });
const figtree = Figtree({ subsets: ["latin"], variable: "--font-figtree" });
const fraunces = Fraunces({ subsets: ["latin"], axes: ["SOFT", "opsz"], variable: "--font-fraunces" });
const newsreader = Newsreader({ subsets: ["latin"], axes: ["opsz"], variable: "--font-newsreader", preload: false });
const sourceSerif = Source_Serif_4({ subsets: ["latin"], axes: ["opsz"], variable: "--font-source-serif", preload: false });
const sourceSans = Source_Sans_3({ subsets: ["latin"], variable: "--font-source-sans", preload: false });
const literata = Literata({ subsets: ["latin"], axes: ["opsz"], variable: "--font-literata", preload: false });
const youngSerif = Young_Serif({ subsets: ["latin"], weight: "400", variable: "--font-young-serif", preload: false });
const onest = Onest({ subsets: ["latin"], variable: "--font-onest", preload: false });

const loaded: Record<FontId, { variable: string }> = {
  "inter": inter,
  "instrument-sans": instrumentSans,
  "space-grotesk": spaceGrotesk,
  "instrument-serif": instrumentSerif,
  "jetbrains-mono": jetBrainsMono,
  "figtree": figtree,
  "fraunces": fraunces,
  "newsreader": newsreader,
  "source-serif": sourceSerif,
  "source-sans": sourceSans,
  "literata": literata,
  "young-serif": youngSerif,
  "onest": onest,
};

export const fontVariables = Object.values(loaded)
  .map((font) => font.variable)
  .join(" ");

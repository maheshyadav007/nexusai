import { useId, type ReactNode } from "react";

// The poured wax: an uneven round with two short runs at the bottom and top left.
const WAX = "M60 4 C70 4 76 8 84 9 C94 11 100 20 106 27 C113 35 116 44 115 54 C118 62 117 72 112 80 C109 89 103 96 95 102 C98 108 97 114 92 114 C87 114 86 108 85 105 C77 110 68 114 58 114 C48 116 38 113 30 108 C21 103 13 96 9 86 C3 77 3 66 5 56 C3 46 7 35 13 27 C9 22 10 15 16 14 C21 13 23 18 25 19 C33 11 44 5 52 5 C55 4 57 4 60 4 Z";

/** A red wax seal pressed with who wrote it, today's date and when the brief was last updated, like
 *  an old letter's (2026-12-05): the page's one date. Its colours are the theme's `seal`, light or
 *  dark. Each line is drawn twice, a dark edge under bright letters, so the date reads on the wax. */
export function WaxSeal({ from, day, time, note }: { from: string; day: string; time: string; note: string }) {
  const id = useId();
  const [body, press, top, bottom] = ["body", "press", "top", "bottom"].map((part) => `${id}-${part}`);
  const pressed = (key: string, lit: boolean, children: ReactNode) => (
    lit ? <g key={key} className="fill-seal-ink">{children}</g> : <g key={key} className="fill-seal-cut opacity-70" transform="translate(0.5 0.7)">{children}</g>
  );
  const words = (lit: boolean) => (
    <>
      <text className="font-sans" fontSize="7.4" letterSpacing="1.6"><textPath href={`#${top}`} startOffset="50%" textAnchor="middle">{from}</textPath></text>
      {/* The date and the time it was updated in the middle, large enough to read; what the time
          is, round the bottom edge (2026-12-05: no weekday). */}
      {note ? <text className="font-sans" fontSize="6.8" letterSpacing="1.6"><textPath href={`#${bottom}`} startOffset="50%" textAnchor="middle">{note}</textPath></text> : null}
      <text x="60" y={time ? 60 : 66} className="font-serif" fontSize="20" textAnchor="middle">{day}</text>
      {time ? <text x="60" y="76" className="font-sans" fontSize="11" fontWeight="600" textAnchor="middle">{time}</text> : null}
    </>
  );
  return (
    <svg aria-hidden viewBox="0 0 120 120" className="wax-seal h-seal w-seal max-sm:h-header max-sm:w-header shrink-0 -rotate-6">
      <defs>
        <radialGradient id={body} cx="38%" cy="32%" r="75%"><stop offset="0" className="seal-lit" /><stop offset="0.55" className="seal-wax" /><stop offset="1" className="seal-shade" /></radialGradient>
        <radialGradient id={press} cx="60%" cy="65%" r="70%"><stop offset="0" className="seal-wax" /><stop offset="0.85" className="seal-shade" /><stop offset="1" className="seal-shade" /></radialGradient>
        <path id={top} d="M30 60 A30 30 0 0 1 90 60" />
        <path id={bottom} d="M33 62 A27 27 0 0 0 87 62" />
      </defs>
      <path d={WAX} fill={`url(#${body})`} />
      <path d="M22 36 C30 20 46 11 62 10" fill="none" className="stroke-seal-light opacity-50" strokeWidth="2.2" strokeLinecap="round" />
      <circle cx="60" cy="60" r="40" fill={`url(#${press})`} />
      <circle cx="60" cy="60" r="40" fill="none" className="stroke-seal-cut opacity-70" strokeWidth="2.4" />
      <circle cx="60" cy="60" r="41.6" fill="none" className="stroke-seal-light opacity-50" strokeWidth="1" />
      <circle cx="60" cy="60" r="34" fill="none" className="stroke-seal-cut opacity-60" strokeWidth="0.9" />
      {pressed("cut", false, words(false))}
      {pressed("lit", true, words(true))}
    </svg>
  );
}

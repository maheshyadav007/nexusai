import type { ReactNode } from "react";

// The stamp's perforated edge: a bite every few units along each side.
const BITES = Array.from({ length: 10 }, (_, i) => 3 + i * 6);

/** A letter on the desk: the paper, its flap, a stamp in the chosen colour and the postmark on top.
 *  Today's one crafted thing (2026-12 look); it says the brief is a letter Posty wrote. */
export function Envelope({ postmark, initial }: { postmark?: ReactNode; initial: string }) {
  return (
    <div aria-hidden className="relative w-thumb-wide shrink-0 -rotate-3">
      <div className="overflow-hidden rounded-md bg-stamp-paper shadow-raised">
        <svg viewBox="0 0 210 140" className="block w-full text-line-strong" fill="none" stroke="currentColor">
          <path d="M0 6 L105 78 L210 6" strokeWidth="1.2" opacity="0.5" />
          <path d="M0 140 L84 66 M210 140 L126 66" strokeWidth="1.2" opacity="0.25" />
          <rect x="16" y="98" width="70" height="4" rx="2" fill="currentColor" stroke="none" opacity="0.3" />
          <rect x="16" y="108" width="52" height="4" rx="2" fill="currentColor" stroke="none" opacity="0.25" />
        </svg>
      </div>
      <svg viewBox="0 0 54 64" className="absolute right-4 top-3 w-7">
        <mask id="envelope-perforation">
          <rect width="54" height="64" fill="white" />
          {BITES.map((x) => <circle key={`t${x}`} cx={x} cy="0" r="2.4" fill="black" />)}
          {BITES.map((x) => <circle key={`b${x}`} cx={x} cy="64" r="2.4" fill="black" />)}
          {BITES.map((y) => <circle key={`l${y}`} cx="0" cy={y} r="2.4" fill="black" />)}
          {BITES.map((y) => <circle key={`r${y}`} cx="54" cy={y} r="2.4" fill="black" />)}
        </mask>
        <rect width="54" height="64" className="fill-accent-fill" mask="url(#envelope-perforation)" />
        {/* Printed on the stamp: the ink that reads on the chosen colour, in either theme. */}
        <rect x="6" y="6" width="42" height="52" className="stroke-accent-fillOn" fill="none" opacity="0.3" />
        <text x="27" y="40" textAnchor="middle" className="fill-accent-fillOn font-serif" fontSize="22" opacity="0.7">{initial}</text>
      </svg>
      {postmark ? <div className="absolute -right-5 -top-3">{postmark}</div> : null}
    </div>
  );
}

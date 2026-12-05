import type { ReactNode } from "react";

/** A letter on the desk: the paper, its flap, and a wax seal pressed on the flap. Today's one crafted
 *  thing; it says the brief is a letter Posty wrote and sealed (2026-12-05: a seal, not a stamp). */
export function Envelope({ seal }: { seal?: ReactNode }) {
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
      {seal ? <div className="absolute inset-0 flex items-center justify-center">{seal}</div> : null}
    </div>
  );
}

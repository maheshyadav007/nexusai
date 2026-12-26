"use client";

import { useId } from "react";

// Four threads each way, over and under in turn, inside a thin ring: the "Thin ring" drawing.
const AT = [22.25, 36.75, 51.25, 65.75] as const;
const WIDTH = 12;
const GAP = 1.25;
const ENDS = [10, 90] as const;

/** One thread's pieces: whole where it's on top, broken where another crosses over it. */
function pieces(under: readonly number[]): [number, number][] {
  const cuts = under.flatMap((at) => [at - GAP, at + WIDTH + GAP]);
  const edges = [ENDS[0], ...cuts, ENDS[1]];
  return Array.from({ length: edges.length / 2 }, (_, n) => [edges[n * 2]!, edges[n * 2 + 1]!]);
}

/** Loom's mark: a small round of woven cloth in a thin ring, in the text's own ink so it suits every theme. */
export function LoomMark({ className = "h-5 w-5 shrink-0" }: { className?: string }) {
  const round = useId();
  return (
    <svg aria-hidden data-loom-mark viewBox="13 13 74 74" className={className} fill="currentColor">
      <clipPath id={round}><circle cx="50" cy="50" r="30.6" /></clipPath>
      <g clipPath={`url(#${round})`}>
        <g transform="rotate(45 50 50)">
          {AT.flatMap((y, row) => pieces(AT.filter((_, column) => (row + column) % 2)).map(([from, to]) => <rect key={`across-${y}-${from}`} x={from} y={y} width={to - from} height={WIDTH} />))}
          <g opacity="0.55">{AT.flatMap((x, column) => pieces(AT.filter((_, row) => (row + column) % 2 === 0)).map(([from, to]) => <rect key={`down-${x}-${from}`} x={x} y={from} width={WIDTH} height={to - from} />))}</g>
        </g>
      </g>
      <circle cx="50" cy="50" r="35.6" fill="none" stroke="currentColor" strokeWidth="2.8" />
    </svg>
  );
}

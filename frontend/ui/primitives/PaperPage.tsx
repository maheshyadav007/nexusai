"use client";

import { useState } from "react";

/** A place on the page, as parts of its width and height. */
export interface PaperBox {
  x: number;
  y: number;
  width: number;
  height: number;
  text?: string;
}

// The drawing's own units across a page. Everything on it is placed in these, so it scales as one.
const ACROSS = 1000;

/**
 * One page of a file, drawn: its picture, the words searched for marked, and its text laid
 * invisibly over it, so it can be selected, copied and read aloud. `soon` is a small picture
 * already at hand, shown until the sharp one arrives.
 */
export function PaperPage({ label, ratio, picture, soon, marks = [], lines = [] }: { label?: string; ratio: number; picture?: string | undefined; soon?: string | undefined; marks?: readonly PaperBox[]; lines?: readonly PaperBox[] }) {
  const [sharp, setSharp] = useState(false);
  const down = ACROSS * ratio;
  const place = (box: PaperBox) => ({ x: box.x * ACROSS, y: box.y * down, width: box.width * ACROSS, height: box.height * down });
  return (
    // A page is white paper in the dark theme too, so what's on it takes the light theme's colours.
    <svg data-theme="nexus-light" viewBox={`0 0 ${ACROSS} ${down}`} {...(label ? { role: "group", "aria-label": label } : { "aria-hidden": true })} className="paper block w-full rounded-xs bg-surface-raised shadow-raised">
      {soon && !sharp ? <image href={soon} width={ACROSS} height={down} preserveAspectRatio="none" /> : null}
      {picture ? <image href={picture} width={ACROSS} height={down} preserveAspectRatio="none" onLoad={() => setSharp(true)} /> : null}
      {marks.map((box, index) => <rect key={index} data-testid="page-mark" {...place(box)} rx={ACROSS / 300} className="paper-mark" />)}
      {lines.map((box, index) => {
        const { x, y, width, height } = place(box);
        return box.text ? <text key={index} x={x} y={y + height * 0.8} fontSize={height} textLength={width} lengthAdjust="spacingAndGlyphs" className="paper-text">{box.text}</text> : null;
      })}
    </svg>
  );
}

const ROWS = 34;
const LETTERS = 62;
const COLUMNS = 5;

/** The first lines of a file that has words but no pages: a note, a letter, a table. */
export function PaperText({ text, table = false }: { text: string; table?: boolean }) {
  const lines: string[] = [];
  for (const line of text.split("\n")) {
    if (lines.length >= ROWS) break;
    if (table) {
      if (line.trim()) lines.push(line);
      continue;
    }
    let rest = line.replace(/^[#>\s*-]+|[*_`|]/g, "").trimEnd();
    do {
      const cut = rest.length > LETTERS ? rest.lastIndexOf(" ", LETTERS) : -1;
      const end = rest.length > LETTERS ? (cut > 0 ? cut : LETTERS) : rest.length;
      lines.push(rest.slice(0, end));
      rest = rest.slice(end).trimStart();
    } while (rest && lines.length < ROWS);
  }
  const step = 38;
  return (
    <svg aria-hidden viewBox={`0 0 ${ACROSS} 1414`} className="paper block w-full rounded-xs bg-surface-raised shadow-raised">
      {lines.slice(0, ROWS).map((line, row) => {
        const cells = table ? line.split("\t").slice(0, COLUMNS) : [line];
        return cells.map((cell, column) => <text key={`${row}-${column}`} x={70 + (column * 860) / COLUMNS} y={100 + row * step} fontSize={26} className="fill-ink-primary">{table ? cell.slice(0, 12) : cell}</text>);
      })}
    </svg>
  );
}

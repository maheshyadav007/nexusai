"use client";

import { useEffect, useState } from "react";

/** How Posty's words are typed in the island while nothing runs (2026-12-01): a letter at a time,
 *  held, erased, then the next, in random order without repeats. */
export const TYPE_MS = 45;
export const ERASE_MS = 18;
export const HOLD_MS = 5000;
export const GAP_MS = 400;
// With less motion asked for, no typing: a whole new word now and then.
export const STILL_SWAP_MS = 30_000;

/** A shuffled bag, so every word comes once before any comes again. */
export function shuffled(words: readonly string[], random: () => number = Math.random): string[] {
  const bag = [...words];
  for (let i = bag.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [bag[i], bag[j]] = [bag[j] as string, bag[i] as string];
  }
  return bag;
}

/** The steps of one word: typed up, held, erased. Each is the text shown and how long it stays. */
export function steps(word: string): { text: string; ms: number; typing: boolean }[] {
  const up = Array.from({ length: word.length }, (_, i) => ({ text: word.slice(0, i + 1), ms: TYPE_MS, typing: true }));
  const held = { text: word, ms: HOLD_MS, typing: false };
  const down = Array.from({ length: word.length }, (_, i) => ({ text: word.slice(0, word.length - i - 1), ms: ERASE_MS, typing: true }));
  return [...up, held, ...down, { text: "", ms: GAP_MS, typing: false }];
}

function prefersStill(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true;
}

/** The word being typed now, and whether the caret shows. Stops while the window is hidden, so
 *  nothing runs in the background, and while `on` is false. */
export function useTypedWord(words: readonly string[], on: boolean): { text: string; typing: boolean } {
  const [shown, setShown] = useState({ text: "", typing: false });
  const [visible, setVisible] = useState(true);

  useEffect(() => {
    const update = () => setVisible(document.visibilityState !== "hidden");
    update();
    document.addEventListener("visibilitychange", update);
    return () => document.removeEventListener("visibilitychange", update);
  }, []);

  useEffect(() => {
    if (!on || !visible || !words.length) return;
    let bag: string[] = [];
    const next = () => {
      if (!bag.length) bag = shuffled(words);
      return bag.pop() as string;
    };
    let timer: ReturnType<typeof setTimeout>;
    if (prefersStill()) {
      const swap = () => {
        setShown({ text: next(), typing: false });
        timer = setTimeout(swap, STILL_SWAP_MS);
      };
      swap();
      return () => clearTimeout(timer);
    }
    let queue = steps(next());
    const tick = () => {
      if (!queue.length) queue = steps(next());
      const step = queue.shift() as { text: string; ms: number; typing: boolean };
      setShown({ text: step.text, typing: step.typing });
      timer = setTimeout(tick, step.ms);
    };
    tick();
    return () => clearTimeout(timer);
  }, [on, visible, words]);

  return shown;
}

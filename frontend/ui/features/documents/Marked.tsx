"use client";

import { useEffect, type ReactNode, type RefObject } from "react";
import { wordsIn } from "./fileList";

/** A line with the words searched for marked. */
export function Marked({ text, words }: { text: string; words: string }) {
  const parts: ReactNode[] = [];
  let at = 0;
  for (const [from, to] of wordsIn(text, words)) {
    parts.push(text.slice(at, from), <mark key={from} className="rounded-xs bg-accent-fill text-accent-fill-on">{text.slice(from, to)}</mark>);
    at = to;
  }
  return <>{parts}{text.slice(at)}</>;
}

/** Marks the words in whatever an opened file shows, without touching what's shown, and goes to the first. */
export function useMarks(box: RefObject<HTMLElement | null>, words: string) {
  useEffect(() => {
    const root = box.current;
    if (!root || !words || !("highlights" in CSS)) return;
    let gone = false;
    const mark = () => {
      const ranges: Range[] = [];
      const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      for (let node = walk.nextNode(); node; node = walk.nextNode()) {
        for (const [from, to] of wordsIn(node.nodeValue ?? "", words)) {
          const range = document.createRange();
          range.setStart(node, from);
          range.setEnd(node, to);
          ranges.push(range);
        }
      }
      CSS.highlights.set("found", new Highlight(...ranges));
      const [first] = ranges;
      if (first && !gone) {
        gone = true;
        first.startContainer.parentElement?.scrollIntoView({ block: "center" });
      }
    };
    mark();
    // Another sheet of a workbook, or a file that has just been read.
    const watch = new MutationObserver(mark);
    watch.observe(root, { childList: true, subtree: true });
    return () => {
      watch.disconnect();
      CSS.highlights.delete("found");
    };
  }, [box, words]);
}

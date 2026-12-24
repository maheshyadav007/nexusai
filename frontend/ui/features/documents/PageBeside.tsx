"use client";

import { useEffect, useLayoutEffect, useRef, useState, type FocusEvent, type PointerEvent, type Ref } from "react";
import type { DocumentLook } from "@/ui/client/contracts.generated";
import { pageUrl, useLook } from "@/ui/client/documents";
import { Beside, GrowFrom, Presence, type Spot } from "@/ui/primitives/Motion";
import { PaperPage, PaperText } from "@/ui/primitives/PaperPage";

// Long enough that running down the list doesn't draw every page passed.
const REST_MS = 80;

interface Line {
  key: string;
  /** The line's middle, from the top of the list. */
  at: number;
  /** Where that is in the window, 0 at its top and 1 at its bottom. */
  part: number;
}

/** Which line is being looked at, by the pointer or the keyboard. */
export function useLine() {
  const [line, setLine] = useState<Line | null>(null);
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const look = (target: EventTarget, box: Element, wait: number) => {
    const row = (target as Element).closest?.<HTMLElement>("[data-file]");
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      if (!row) return setLine(null);
      const here = row.getBoundingClientRect();
      const middle = here.top + here.height / 2;
      setLine({ key: row.dataset.file ?? "", at: middle - box.getBoundingClientRect().top, part: Math.min(1, Math.max(0, middle / window.innerHeight)) });
    }, wait);
  };
  return {
    line,
    handlers: {
      onPointerOver: (event: PointerEvent) => { if (event.pointerType === "mouse") look(event.target, event.currentTarget, REST_MS); },
      onPointerLeave: (event: PointerEvent) => look(document.body, event.currentTarget, REST_MS),
      onFocus: (event: FocusEvent) => look(event.target, event.currentTarget, 0),
      onBlur: (event: FocusEvent) => { if (!event.currentTarget.contains(event.relatedTarget)) look(document.body, event.currentTarget, REST_MS); },
    },
  };
}

export function Paper({ fileKey, look }: { fileKey: string; look: DocumentLook }) {
  const page = look.page ?? 0;
  const size = look.pages[page];
  if (size) return <PaperPage ratio={size.height / size.width} picture={pageUrl(fileKey, page, look.version ?? "", false)} marks={look.marks ?? []} />;
  return <PaperText text={look.text ?? ""} table={look.kind === "table"} />;
}

/** The page of the line being looked at, in the margin beside the list. The last one stays until the
 *  next is ready. `from`: where the file was open a moment ago, so it's seen going back. */
export function PageBeside({ line, words, from, onShown, ref }: { line: Line | null; words: string; from: Spot | null; onShown: () => void; ref?: Ref<HTMLDivElement> }) {
  const look = useLook(line?.key ?? null, words);
  const [shown, setShown] = useState<{ line: Line; look: DocumentLook } | null>(null);
  useLayoutEffect(() => {
    if (!line || look.isError) setShown(null);
    else if (look.data) setShown(look.data.pages.length || look.data.text?.trim() ? { line, look: look.data } : null);
  }, [line, look.data, look.isError]);
  useEffect(() => {
    if (shown && from) onShown();
  }, [shown, from, onShown]);
  return (
    <div aria-hidden data-testid="page-beside" className="file-beside pointer-events-none absolute top-0">
      <Presence>
        {shown ? (
          <Beside key="page" at={shown.line.at} part={shown.line.part} still={from !== null}>
            <GrowFrom ref={ref} from={from}><Paper key={shown.line.key} fileKey={shown.line.key} look={shown.look} /></GrowFrom>
          </Beside>
        ) : null}
      </Presence>
    </div>
  );
}

"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { t } from "@/ui/strings";
import { Button } from "./Button";

/** The top half of Today. What doesn't fit scrolls in it, and it says so, so no line is missed. */
export function ScrollHalf({ children, ...rest }: { children: ReactNode; "data-testid"?: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [below, setBelow] = useState(false);
  const measure = useCallback(() => {
    const at = box.current;
    if (at) setBelow(at.scrollHeight - at.clientHeight - at.scrollTop > 4);
  }, []);
  useEffect(() => {
    const at = box.current;
    if (!at) return;
    // The box and what's in it: lines arrive, and a list opens.
    const sizes = new ResizeObserver(measure);
    const watch = () => [at, ...at.children].forEach((one) => sizes.observe(one));
    const added = new MutationObserver(() => { watch(); measure(); });
    added.observe(at, { childList: true, subtree: true });
    watch();
    return () => { sizes.disconnect(); added.disconnect(); };
  }, [measure]);
  return (
    <div ref={box} onScroll={measure} className="today-half flex flex-col gap-7" {...rest}>
      {children}
      {below ? <div className="today-below"><Button variant="secondary" onClick={() => box.current?.scrollBy({ top: box.current.clientHeight * 0.8, behavior: "smooth" })}>{t("today.brief.below")}</Button></div> : null}
    </div>
  );
}

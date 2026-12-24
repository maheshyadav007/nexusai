"use client";

import { AnimatePresence, motion, useAnimate, useReducedMotion } from "motion/react";
import { useEffect, useImperativeHandle, useLayoutEffect, useRef, useState, type ButtonHTMLAttributes, type ComponentProps, type HTMLAttributes, type ReactNode } from "react";
import type { Ref } from "react";
import { QUICK, readSpace, SMOOTH, SLOW } from "./motionValues";

export { readSpace } from "./motionValues";

/**
 * The only door to animation. Screens name what's happening (something appeared, opened, changed)
 * and this file decides how it moves, so changing how the app feels means editing one place.
 */

const RISE = { initial: { opacity: 0, y: 8 }, animate: { opacity: 1, y: 0 }, exit: { opacity: 0, y: 8 } };
// Between things that arrive one after another, in seconds.
const SEQUENCE_GAP = 0.32;
const STILL = { duration: 0 };

/** How long things take. Someone who asked for less motion gets none, including fades. */
export function useFeel() {
  const still = useReducedMotion();
  return still ? { quick: STILL, smooth: STILL, slow: STILL, gap: 0 } : { quick: QUICK, smooth: SMOOTH, slow: SLOW, gap: SEQUENCE_GAP };
}

type RiseTag = "div" | "li" | "article" | "section";

/** Keeps what's leaving on screen until it has finished moving. */
export function Presence({ children, onFirstRender = false }: { children: ReactNode; onFirstRender?: boolean }) {
  return <AnimatePresence initial={onFirstRender}>{children}</AnimatePresence>;
}

/** Something arriving: a message, a card, a row. `settle` slides the others out of its way, and `delay` is its place in a sequence. */
export function Rise({ as = "div", settle, delay = 0, ...props }: { as?: RiseTag; settle?: boolean | "position"; delay?: number } & HTMLAttributes<HTMLElement>) {
  const feel = useFeel();
  const Tag = motion[as] as typeof motion.div;
  return <Tag {...RISE} transition={{ ...feel.smooth, delay: delay * feel.gap }} {...(settle ? { layout: settle } : {})} {...(props as ComponentProps<typeof motion.div>)} />;
}

/** A button that comes and goes, such as the jump to the latest message. */
export function RiseButton(props: ButtonHTMLAttributes<HTMLButtonElement>) {
  const feel = useFeel();
  return <motion.button type="button" {...RISE} transition={feel.quick} {...(props as ComponentProps<typeof motion.button>)} />;
}

/** More detail opening in place. `onOpened` comes once it has unfolded. */
export function Reveal({ open, onOpened, children }: { open: boolean; onOpened?: () => void; children: ReactNode }) {
  const feel = useFeel();
  return (
    <AnimatePresence initial={false}>
      {open ? (
        <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={feel.smooth} {...(onOpened ? { onAnimationComplete: () => { if (open) onOpened(); } } : {})} className="overflow-hidden">
          {children}
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
}

/** The arrow on anything that opens. */
export function Turn({ open, children }: { open: boolean; children: ReactNode }) {
  const feel = useFeel();
  return (
    <motion.span initial={false} animate={{ rotate: open ? 90 : 0 }} transition={feel.quick} className="inline-flex">
      {children}
    </motion.span>
  );
}

/** The highlight behind what's selected. It glides from the last one to this one. */
/** The one look for "this is chosen": ink washed over whatever is behind it, gliding between choices. */
export function ActiveMark({ group, className = "absolute inset-0 rounded-md bg-selected" }: { group: string; className?: string }) {
  const feel = useFeel();
  return <motion.span layoutId={group} transition={feel.smooth} className={className} />;
}

/** A word or icon that changes in place, so the change is seen rather than just happening. */
export function Swap({ value, children, className = "inline-flex" }: { value: string | number | boolean; children: ReactNode; className?: string }) {
  const feel = useFeel();
  return (
    <AnimatePresence initial={false} mode="popLayout">
      <motion.span key={String(value)} initial={{ opacity: 0, y: 4, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -4, scale: 0.96 }} transition={feel.quick} className={className}>
        {children}
      </motion.span>
    </AnimatePresence>
  );
}

/** A count. It gives a small pop when the number changes, and not when the page first draws. */
export function CountPop({ value, className = "" }: { value: number; className?: string }) {
  const feel = useFeel();
  const seen = useRef(value);
  const changed = seen.current !== value;
  useEffect(() => {
    seen.current = value;
  }, [value]);
  return (
    <motion.span key={value} initial={changed ? { scale: 0.7, opacity: 0.4 } : false} animate={{ scale: 1, opacity: 1 }} transition={feel.quick} className={`inline-block tabular-nums ${className}`}>
      {value.toLocaleString()}
    </motion.span>
  );
}

/** A tick landing in its box. */
export function Tick({ children }: { children: ReactNode }) {
  const feel = useFeel();
  return (
    <motion.span initial={{ scale: 0.4, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={feel.quick} className="inline-flex">
      {children}
    </motion.span>
  );
}

/** A card whose content changes size. It eases to the new height instead of jumping. */
export function Grow({ children }: { children: ReactNode }) {
  const feel = useFeel();
  const inner = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState<number | "auto">("auto");
  useEffect(() => {
    const element = inner.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => setHeight(element.offsetHeight));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return (
    <motion.div initial={false} animate={{ height }} transition={feel.smooth} className="overflow-hidden">
      <div ref={inner}>{children}</div>
    </motion.div>
  );
}

/** Guided steps rise into place. Going back reverses the vertical direction. */
export function Steps({ step, forward, children }: { step: string; forward: boolean; children: ReactNode }) {
  const feel = useFeel();
  const offset = forward ? 16 : -16;
  return (
    <AnimatePresence initial={false} mode="wait">
      <motion.div key={step} className="flex min-h-0 flex-1 flex-col" initial={{ opacity: 0, y: offset }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -offset }} transition={feel.smooth}>
        {children}
      </motion.div>
    </AnimatePresence>
  );
}

/** A new screen arriving. */
export function PageEnter({ children }: { children: ReactNode }) {
  const feel = useFeel();
  return (
    <motion.div initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={feel.smooth} className="h-full">
      {children}
    </motion.div>
  );
}

export interface Spot {
  left: number;
  top: number;
  width: number;
}

/** Something that was just seen elsewhere at another size: it grows, or shrinks, from there to its
 *  place here. With nowhere to come from, it simply appears. */
export function GrowFrom({ from, className = "", children, ref }: { from: Spot | null; className?: string; children: ReactNode; ref?: Ref<HTMLDivElement> }) {
  const feel = useFeel();
  const [scope, animate] = useAnimate<HTMLDivElement>();
  useLayoutEffect(() => {
    const here = scope.current.getBoundingClientRect();
    if (!from || !here.width || !feel.slow.duration) return;
    const run = animate(scope.current, { x: [from.left - here.left, 0], y: [from.top - here.top, 0], scale: [from.width / here.width, 1] }, feel.slow);
    return () => run.complete();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- it happens as it arrives, and only then
  }, []);
  useImperativeHandle(ref, () => scope.current);
  return <div ref={scope} className={`origin-top-left ${className}`}>{children}</div>;
}

/** What stands beside a list, gliding to whichever line is being looked at. `at` is that line's
 *  middle, `part` how far down the window it is: near the top it hangs below the line, near the
 *  bottom it stands above it, so it's always whole. `still`: it's there at once, since what's in it
 *  is what moves. */
export function Beside({ at, part, still = false, children }: { at: number; part: number; still?: boolean; children: ReactNode }) {
  const feel = useFeel();
  const lift = `${-100 * part}%`;
  return (
    <motion.div initial={still ? false : { opacity: 0, x: 8, y: at }} animate={{ opacity: 1, x: 0, y: at }} exit={{ opacity: 0, x: 8 }} transition={feel.smooth}>
      <motion.div initial={{ y: lift }} animate={{ y: lift }} transition={feel.smooth}>{children}</motion.div>
    </motion.div>
  );
}

/** Space opening beside the page, in time with what slides into it. */
export function Room({ width }: { width: string | null }) {
  const feel = useFeel();
  return <motion.div aria-hidden initial={false} animate={{ width: width ? readSpace(width) : 0 }} transition={feel.smooth} className="shrink-0" />;
}

/** The one panel that either floats or sits against the edge, and moves between the two. */
export function SlidePanel({ attached, place, ...props }: { attached: boolean; place: { top: number; right: number; bottom: number; borderRadius: number | string } } & HTMLAttributes<HTMLElement> & { ref?: Ref<HTMLElement> }) {
  const feel = useFeel();
  const away = { opacity: 0, x: attached ? 32 : 0, y: attached ? 0 : 12 };
  return <motion.section initial={{ ...away, ...place }} animate={{ opacity: 1, x: 0, y: 0, ...place }} exit={away} transition={feel.slow} {...(props as ComponentProps<typeof motion.section>)} />;
}

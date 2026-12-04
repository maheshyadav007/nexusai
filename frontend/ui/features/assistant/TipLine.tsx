"use client";

import { useEffect, useMemo, useState } from "react";
import { desktopApi } from "@/ui/client/desktop";
import { useLeadName } from "@/ui/client/home";
import { Kbd } from "@/ui/primitives/Kbd";
import { Pressable } from "@/ui/primitives/Pressable";
import { t, type StringKey } from "@/ui/strings";

// Long enough to read a line twice before the next one rolls up.
const EVERY_MS = 8000;
const STARTERS = ["chat.starter.today", "chat.starter.mail", "chat.starter.reminder"] as const;
const TIPS = ["tips.slash", "tips.matters", "tips.brief", "tips.routine", "tips.private"] as const;

// Where the shortcut's keycap goes inside the sentence.
const KEY_MARK = "\u0000";

/** The sentence with the keycap set in place of the mark, spaced like a word. */
function withKey(text: string, key: string) {
  const [before, after] = text.split(KEY_MARK);
  return <>{before}<Kbd>{key}</Kbd>{after}</>;
}

type Tip = { kind: "ask"; key: StringKey } | { kind: "tip"; key: StringKey };

/** One line above the chat box that rolls through things to ask and ways to use the app, one at a
 *  time, pausing while the pointer is on it (2026-12 look). Only features that exist are named. */
export function TipLine({ onAsk }: { onAsk?: (text: string) => void }) {
  const lead = useLeadName();
  const [at, setAt] = useState(0);
  const [paused, setPaused] = useState(false);
  const [app, setApp] = useState(false);
  const [mac, setMac] = useState(false);
  useEffect(() => {
    setApp(Boolean(desktopApi()));
    setMac(/Mac/i.test(navigator.platform));
  }, []);
  const tips = useMemo<Tip[]>(() => {
    const asks: Tip[] = onAsk ? STARTERS.map((key) => ({ kind: "ask", key })) : [];
    const ways: Tip[] = [{ kind: "tip", key: app ? "tips.ctrl.app" : "tips.ctrl.browser" }, ...TIPS.map((key) => ({ kind: "tip" as const, key }))];
    // Asking and the ways to use the app take turns.
    return Array.from({ length: Math.max(asks.length, ways.length) }, (_, i) => [asks[i], ways[i]]).flat().filter((tip): tip is Tip => Boolean(tip));
  }, [app, onAsk]);
  useEffect(() => {
    if (paused || tips.length < 2) return;
    const timer = setInterval(() => setAt((current) => (current + 1) % tips.length), EVERY_MS);
    return () => clearInterval(timer);
  }, [paused, tips.length]);
  // One press of the key, as the keycap shows it ("Ctrl", or ⌥ on a Mac).
  const key = t(mac ? "shortcuts.tapTwice.mac" : "shortcuts.tapTwice").split(" ")[0] ?? "";
  return (
    <div role="note" aria-label={t("tips.label")} data-testid="tip-line" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)} onFocus={() => setPaused(true)} onBlur={() => setPaused(false)} className="flex items-center gap-3 px-1">
      <div className="h-5 min-w-0 flex-1 overflow-hidden">
        <ul aria-live="off" data-at={at} className="tip-roll flex flex-col transition-transform duration-slow">
          {tips.map((tip, index) => (
            <li key={tip.key} aria-hidden={index !== at} className="flex h-5 min-w-0 items-center gap-1 truncate text-sm text-ink-muted">
              {tip.kind === "ask" ? (
                <>
                  <span className="text-ink-secondary">{t("tips.try")}</span>
                  <Pressable tabIndex={index === at ? 0 : -1} onClick={() => onAsk?.(t(tip.key))} className="focus-ring min-w-0 truncate rounded-sm text-ink-primary underline decoration-line-strong underline-offset-2 hover:decoration-ink-primary">{t(tip.key)}</Pressable>
                </>
              ) : (
                <span className="truncate">{tip.key.startsWith("tips.ctrl") ? withKey(t(tip.key, { agent: lead, key: KEY_MARK }), key) : t(tip.key, { agent: lead })}</span>
              )}
            </li>
          ))}
        </ul>
      </div>
      {tips.length > 1 ? (
        <Pressable aria-label={t("tips.next")} onClick={() => setAt((current) => (current + 1) % tips.length)} className="focus-ring flex shrink-0 items-center gap-1 rounded-sm p-1">
          {tips.map((tip, index) => <span key={tip.key} aria-hidden className={`h-1 rounded-full transition-colors duration-normal ${index === at ? "w-3 bg-stamp-ink" : "w-1 bg-line-strong"}`} />)}
        </Pressable>
      ) : null}
    </div>
  );
}

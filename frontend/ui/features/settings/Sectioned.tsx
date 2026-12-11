"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useLeadName } from "@/ui/client/home";
import { useDeveloperOptions } from "@/ui/client/settings";
import { Icon } from "@/ui/icons";
import { ErrorBoundary } from "@/ui/primitives/ErrorBoundary";
import { Kbd } from "@/ui/primitives/Kbd";
import { ActiveMark, Rise } from "@/ui/primitives/Motion";
import { NAV_ACTIVE, NAV_ROW, navRowState } from "@/ui/primitives/navRow";
import { ROW_SIZE } from "@/ui/primitives/rowSize";
import { BareInput, Pressable } from "@/ui/primitives/Pressable";
import { t, type StringKey } from "@/ui/strings";

/** One titled part of a section: what search finds (its title and the names of its rows), and
 *  its id, which old links such as ?section=rules still open, scrolled to. */
export interface Part {
  id: string;
  title: StringKey;
  find?: readonly StringKey[];
  content: () => ReactNode;
}

export interface Section {
  id: string;
  label: StringKey;
  parts: readonly Part[];
  developer?: boolean;
}

/** Settings and Back office are the same page: sections on the left, the chosen one's groups on the
 *  right, and a search over every part (2026-12 look). `soon`: names shown greyed, not yet there.
 *  `moved`: old section ids that live on another page now, and where. */
export function SectionedBody({ sections, base, label, soon = [], moved = {}, overPage = false, opening }: { sections: readonly Section[]; base: string; label: string; soon?: readonly StringKey[]; moved?: Readonly<Record<string, string>>; overPage?: boolean; opening?: string }) {
  const router = useRouter();
  // `opening`: what an old address (such as /connectors) opens when the address names nothing.
  const requested = useSearchParams().get("section") ?? opening ?? null;
  const developer = useDeveloperOptions();
  // Names may say the lead agent's name, as "How Posty thinks" does.
  const agent = useLeadName();
  const shown = sections.filter((section) => developer || !section.developer);
  const owner = shown.find((section) => section.id === requested || section.parts.some((part) => part.id === requested));
  const current = owner ?? (shown[0] as Section);
  const part = owner && owner.id !== requested ? requested : null;
  const away = requested ? moved[requested] : undefined;
  useEffect(() => {
    if (away) router.replace(away);
  }, [away, router]);
  // An old link to one part opens its section scrolled to it.
  useEffect(() => {
    const target = part ? document.getElementById(`part-${part}`) : null;
    if (!target) return;
    const go = () => target.scrollIntoView({ block: "start" });
    go();
    // Parts above it still loading push it down: follow it until they settle or the person scrolls.
    const watch = new ResizeObserver(go);
    watch.observe(target.parentElement ?? target);
    const stop = () => watch.disconnect();
    const settled = window.setTimeout(stop, 2000);
    window.addEventListener("wheel", stop, { once: true });
    window.addEventListener("keydown", stop, { once: true });
    return () => {
      stop();
      window.clearTimeout(settled);
      window.removeEventListener("wheel", stop);
      window.removeEventListener("keydown", stop);
    };
  }, [part]);
  const href = (id: string) => `${base}?section=${id}`;
  // On the full page a section changes in place: a router push to the same page would be caught
  // by the over-the-page route and open a second copy on top. Over the page, the router replaces.
  const go = (id: string) => {
    if (overPage) router.replace(href(id), { scroll: false });
    else window.history.pushState(null, "", href(id));
  };
  // Side by side only where both fit; narrower, the sections sit above as a row that wraps.
  return (
    <div className={`flex flex-col items-stretch gap-0 lg:flex-row ${overPage ? "min-h-0 flex-1" : ""}`}>
      <nav aria-label={label} className={`flex shrink-0 flex-col gap-4 p-3 lg:w-rail-wide ${overPage ? "lg:h-full lg:overflow-y-auto" : "lg:sticky lg:top-0 lg:self-start"}`}>
        <SectionSearch sections={shown} agent={agent} onPick={go} />
        <ul className="flex flex-wrap gap-px lg:flex-col">
          {shown.map((section) => (
            <li key={section.id}>
              <Link
                href={href(section.id)}
                onClick={(event) => {
                  // A plain click changes section in place; with a modifier it opens as a link would.
                  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
                  event.preventDefault();
                  go(section.id);
                }}
                aria-current={section.id === current.id ? "page" : undefined}
                // The sidebar's own row: one size and look for every list you pick from (2026-12-05).
                className={`${NAV_ROW} ${navRowState(section.id === current.id)}`}
              >
                {section.id === current.id ? <ActiveMark group={`${base}-active`} className={NAV_ACTIVE} /> : null}
                <span className="relative">{t(section.label, { agent })}</span>
              </Link>
            </li>
          ))}
          {soon.map((key) => (
            <li key={key} aria-disabled="true" data-testid="section-soon" className={`flex items-center justify-between ${ROW_SIZE} text-ink-faint`}>
              {t(key)}
              <span className="text-sm">{t("settings.soon")}</span>
            </li>
          ))}
        </ul>
      </nav>
      <div className={`min-w-0 flex-1 lg:pl-6 ${overPage ? "h-full overflow-y-auto" : ""}`}>
        <ErrorBoundary key={current.id}>
          <Rise key={current.id} className="group-stack">
            {current.parts.map((item) => (
              // The linked part is at least a screen tall, so a short last one can still reach the top.
              <div key={item.id} id={`part-${item.id}`} className={`group-part scroll-mt-5 ${item.id === part ? "min-h-screen" : ""}`}>
                {item.content()}
              </div>
            ))}
          </Rise>
        </ErrorBoundary>
      </div>
    </div>
  );
}

const typing = (target: EventTarget | null) => target instanceof HTMLElement && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));

/** Finds a part by its name or the names of its rows, and says which section it's in. "/" opens it. */
function SectionSearch({ sections, agent, onPick }: { sections: readonly Section[]; agent: string; onPick: (id: string) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  useEffect(() => {
    const open = (event: KeyboardEvent) => {
      if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey || typing(event.target)) return;
      event.preventDefault();
      input.current?.focus();
    };
    window.addEventListener("keydown", open);
    return () => window.removeEventListener("keydown", open);
  }, []);
  const index = useMemo(
    () => sections.flatMap((section) => section.parts.map((part) => ({ id: part.id, title: t(part.title, { agent }), where: t(section.label, { agent }), words: [part.title, ...(part.find ?? [])].map((key) => t(key, { agent })).join(" ").toLowerCase() }))),
    [sections, agent],
  );
  const words = query.trim().toLowerCase();
  const found = words ? index.filter((entry) => entry.words.includes(words)) : [];
  const pick = (id: string) => {
    setQuery("");
    onPick(id);
  };
  return (
    <div className="relative">
      <label className="flex items-center gap-2 rounded-md bg-surface-raised px-3 py-1 text-md text-ink-muted shadow-raised focus-within:text-ink-primary">
        <Icon name="search" />
        <span className="sr-only">{t("settings.search")}</span>
        <BareInput
          ref={input}
          type="search"
          data-testid="settings-search"
          value={query}
          placeholder={t("settings.search.short")}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && found[0]) pick(found[0].id);
            if (event.key === "Escape") {
              setQuery("");
              event.currentTarget.blur();
            }
          }}
          className="min-w-0 flex-1 py-1 outline-none"
        />
        {!query ? <Kbd>/</Kbd> : null}
      </label>
      {words ? (
        <ul aria-label={t("settings.search.results")} className="absolute inset-x-0 top-full z-float mt-1 flex flex-col rounded-md border border-line-subtle bg-surface-raised p-1 shadow-overlay">
          {found.length ? found.map((entry) => (
            <li key={entry.id}>
              <Pressable data-testid="settings-search-result" onClick={() => pick(entry.id)} className="focus-ring flex w-full flex-col rounded-sm px-2 py-1 text-left hover:bg-hover">
                <span className="text-md text-ink-primary">{entry.title}</span>
                <span className="text-sm text-ink-muted">{t("settings.search.in", { section: entry.where })}</span>
              </Pressable>
            </li>
          )) : <li className="px-2 py-1 text-sm text-ink-muted">{t("settings.search.none")}</li>}
        </ul>
      ) : null}
    </div>
  );
}

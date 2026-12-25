"use client";

import type { ReactNode } from "react";
import { Icon, type IconName } from "@/ui/icons";
import { Popover } from "./Popover";
import { Pressable } from "./Pressable";
import { quickLook } from "./SourceRef";
import { Tooltip } from "./Tooltip";

const MARK = "focus-ring mx-px rounded-sm align-super text-xs tabular-nums text-accent-default underline-offset-2 hover:underline";

/** The words an answer rests on, as the document has them. */
export interface CitedWords {
  before: string;
  words: string;
  after: string;
}

function Proof({ proof, title }: { proof: CitedWords; title: string }) {
  return (
    <div data-testid="citation-proof">
      <p className="whitespace-pre-line break-words px-4 py-3 font-serif text-md leading-reading text-ink-secondary">
        {proof.before}<mark className="rounded-sm bg-accent-fill text-accent-fillOn">{proof.words}</mark>{proof.after}
      </p>
      <p className="truncate border-t border-line-subtle px-4 py-2 text-sm text-ink-muted">{title}</p>
    </div>
  );
}

/** A small number after a statement, naming its source on hover and previewing it on click. */
export function CitationMark({ number, title, proof, label, href, onOpen, onOpenFull }: { number: string; title?: string | undefined; proof?: CitedWords | undefined; label: string; href?: string | undefined; onOpen?: (() => void) | undefined; onOpenFull?: (() => void) | undefined }) {
  const mark = href && onOpen ? (
    <a href={href} aria-label={label} data-testid="citation" {...quickLook(onOpen, onOpenFull)} className={MARK}>{number}</a>
  ) : (
    <Pressable aria-label={label} data-testid="citation" onClick={onOpen} className={MARK}>{number}</Pressable>
  );
  if (title && proof) return <Tooltip look="card" content={<Proof proof={proof} title={title} />}>{mark}</Tooltip>;
  return title ? <Tooltip content={title}>{mark}</Tooltip> : mark;
}

export interface SourceRow {
  id: string;
  icon: IconName;
  title: string;
  detail: string;
  number?: number | null | undefined;
  onOpen: () => void;
}

function Row({ source }: { source: SourceRow }) {
  return (
    <li data-testid="source-row">
      <Pressable onClick={source.onOpen} className="flex w-full items-center gap-2 rounded-md px-2 py-1 text-left transition-colors duration-fast hover:bg-hover">
        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-sm bg-surface-sunken text-ink-muted"><Icon name={source.icon} className="h-3 w-3" /></span>
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-md text-ink-primary">{source.number ? `${source.number}. ` : ""}{source.title}</span>
          {source.detail ? <span className="truncate text-sm text-ink-muted">{source.detail}</span> : null}
        </span>
      </Pressable>
    </li>
  );
}

// After Beautiful UI's Streaming Text: the count with a few tiles, and the list a click away.
const TILES_SHOWN = 3;

/** How many sources an answer drew on. It stays in view when the rest of the action bar hides. */
/** `quiet` drops the border and matches a quiet button's size, to sit in a row of them. */
export function SourcesPill({ label, sources, heading, children, quiet = false }: { label: string; sources: readonly SourceRow[]; heading?: { cited: string; read: string }; children?: ReactNode; quiet?: boolean }) {
  const cited = sources.filter((source) => source.number);
  const read = sources.filter((source) => !source.number);
  return (
    <Popover
      label={label}
      trigger={
        <Pressable data-testid="sources-pill" aria-label={label} className={`inline-flex items-center gap-1 tabular-nums text-ink-secondary transition-colors duration-fast hover:bg-hover ${quiet ? "rounded-md px-3 py-2 text-md" : "rounded-full border border-line-subtle py-px pl-1 pr-2 text-sm"}`}>
          <span className="flex -space-x-1">
            {sources.slice(0, TILES_SHOWN).map((source) => (
              <span key={source.id} className="flex h-4 w-4 items-center justify-center rounded-sm border border-surface-page bg-surface-sunken text-ink-muted">
                <Icon name={source.icon} className="h-3 w-3" />
              </span>
            ))}
          </span>
          {label}
        </Pressable>
      }
    >
      <div className="flex max-h-popover flex-col gap-2 overflow-y-auto">
        {cited.length ? (
          <section>
            {heading && read.length ? <h3 className="px-2 pb-1 text-sm text-ink-muted">{heading.cited}</h3> : null}
            <ul>{cited.map((source) => <Row key={source.id} source={source} />)}</ul>
          </section>
        ) : null}
        {read.length ? (
          <section>
            {heading ? <h3 className="px-2 pb-1 text-sm text-ink-muted">{heading.read}</h3> : null}
            <ul>{read.map((source) => <Row key={source.id} source={source} />)}</ul>
          </section>
        ) : null}
        {children}
      </div>
    </Popover>
  );
}

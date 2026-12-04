"use client";

import type { ReactNode } from "react";
import { useEmbedded } from "./Page";

/** A screen's name, one line on what's here, and at most one action. Inside another page only the
 *  action stays. */
export function PageHeader({ title, summary, action }: { title: string; summary?: ReactNode; action?: ReactNode }) {
  const embedded = useEmbedded();
  if (embedded) return action ? <div className="flex justify-end">{action}</div> : null;
  return (
    <header className="flex items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="ink-tone font-serif text-display">{title}</h1>
        {summary ? <p className="mt-1 text-md tabular-nums text-ink-secondary">{summary}</p> : null}
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </header>
  );
}

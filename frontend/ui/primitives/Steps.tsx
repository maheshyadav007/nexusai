import type { ReactNode } from "react";
import { ContextMenu } from "./ContextMenu";
import type { MenuItem } from "./menuItems";

export type StepState = "done" | "current" | "open";

/** The steps of a piece of work, the same wherever they show. */
export function Steps({ children }: { children: ReactNode }) {
  return <ol className="flex flex-col">{children}</ol>;
}

/** One step: its mark, what it is in full, what came of it in small grey under it, and when on hover. `card` when the steps
 *  stand on a card rather than in a sheet. */
export function Step({ mark, state, text, result, time, items = [], card = false, children }: { mark: ReactNode; state: StepState; text: ReactNode; result?: ReactNode; time?: ReactNode; items?: MenuItem[]; card?: boolean; children?: ReactNode }) {
  return (
    <li data-testid="task-step" data-state={state} className="group/step relative flex flex-col gap-2 pb-5 last:pb-0">
      {/* A thin line joins the steps, from under one mark to over the next. */}
      <span aria-hidden className="absolute bottom-1 left-2 top-6 border-l border-line-subtle group-last/step:hidden" />
      <ContextMenu items={items}>
        <div className="flex items-start gap-3 rounded-sm data-[state=open]:bg-hover">
          <span className="mt-px flex h-4 shrink-0 items-center">{mark}</span>
          <span className="flex min-w-0 flex-1 flex-col gap-1">
            <span className={`break-words text-md ${state === "open" ? "text-ink-muted" : "text-ink-primary"}`}>{text}</span>
            {result ? <span data-testid="step-result" className="whitespace-pre-line break-words text-sm text-ink-muted">{result}</span> : null}
          </span>
          {time ? <span className={`absolute right-0 top-0 whitespace-nowrap pl-2 ${card ? "bg-surface-card" : "bg-surface-raised"} text-sm tabular-nums text-ink-muted opacity-0 transition-opacity duration-fast group-focus-within/step:opacity-100 group-hover/step:opacity-100`}>{time}</span> : null}
        </div>
      </ContextMenu>
      {children}
    </li>
  );
}

import { Icon } from "@/ui/icons";

export type MarkState = "asks" | "working" | "next" | "done" | "stopped";

/** Where a piece of work is, first in its row: half full while it waits for the person, turning
 *  while it's worked on, dotted until its time comes, ticked when done. */
export function StateMark({ state }: { state: MarkState }) {
  if (state === "done") return <Icon name="check" className="h-4 w-4 shrink-0 text-ink-muted" />;
  if (state === "stopped") return <Icon name="close" className="h-4 w-4 shrink-0 text-ink-muted" />;
  const look = state === "asks" ? "text-agent-waiting" : state === "working" ? "animate-spin text-agent-running motion-reduce:animate-none" : "text-ink-muted";
  return (
    <svg aria-hidden viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" className={`h-4 w-4 shrink-0 ${look}`}>
      {state === "asks" ? <><circle cx="8" cy="8" r="6" /><path d="M8 4.5a3.5 3.5 0 0 1 0 7z" fill="currentColor" stroke="none" /></>
        : state === "working" ? <><circle cx="8" cy="8" r="6" className="text-line-strong" stroke="currentColor" /><path d="M8 2a6 6 0 0 1 6 6" /></>
        : <circle cx="8" cy="8" r="6" strokeDasharray="0.1 3.04" />}
    </svg>
  );
}

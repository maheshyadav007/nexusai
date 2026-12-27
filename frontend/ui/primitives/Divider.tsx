import type { ReactNode } from "react";
import { Icon, type IconName } from "@/ui/icons";

export function Divider() {
  return <hr className="border-line-subtle" />;
}

/** A day's name in the middle of a hairline, for a narrow list such as mail. Pages and the chat list
 *  use a folding `Section` instead (2026-12-27). */
export function DividerTitle({ testid, className = "", children }: { testid?: string; className?: string; children: ReactNode }) {
  return (
    <div data-testid={testid} className={`flex items-center gap-4 ${className}`}>
      <span aria-hidden className="h-px flex-1 bg-line-subtle" />
      <h2 className="shrink-0 font-serif text-md text-ink-secondary">{children}</h2>
      <span aria-hidden className="h-px flex-1 bg-line-subtle" />
    </div>
  );
}

/** A moment in a conversation, marked by a hairline either side: work handed out, reported back,
 *  or everything closed. One look for every such line, so each kind reads the same. */
export function MarkLine({ icon, label, detail, end, tone = "muted" }: { icon: IconName; label: ReactNode; detail?: ReactNode; end?: ReactNode; tone?: "muted" | "done" }) {
  return (
    <div role="note" className="flex items-center gap-3 py-1 text-sm">
      <span aria-hidden className="h-px w-5 shrink-0 grow bg-line-subtle" />
      <span className="flex min-w-0 items-center gap-2">
        <Icon name={icon} className={`h-3 w-3 shrink-0 ${tone === "done" ? "text-status-success" : "text-ink-muted"}`} />
        <span className="shrink-0 text-ink-secondary">{label}</span>
        {detail ? <span className="min-w-0 truncate text-ink-muted">{detail}</span> : null}
        {end}
      </span>
      <span aria-hidden className="h-px w-5 shrink-0 grow bg-line-subtle" />
    </div>
  );
}

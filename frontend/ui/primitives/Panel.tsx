import type { ReactNode } from "react";
import { Icon, type IconName } from "@/ui/icons";
import { AttentionCount } from "./AttentionCount";

/** A part of a page, such as "Waiting on you": a soft tonal area on the sheet, never a bordered
 *  box. Its icon takes the accent only when the part needs the person (`urgent`); its count then
 *  asks for attention. `bare` drops the area, inside something that already draws one;
 *  `headless` drops the heading too, where a tab already names it, and keeps only its action. */
export function Panel({ id, icon, title, count, urgent = false, hint, action, bare = false, headless = false, tight = false, children }: { id?: string; icon: IconName; title: string; count?: number; urgent?: boolean; hint?: string; action?: ReactNode; bare?: boolean; headless?: boolean; tight?: boolean; children: ReactNode }) {
  return (
    <section id={id} aria-label={title} className={`flex scroll-mt-4 flex-col ${tight ? "gap-1" : "gap-3"} ${bare ? "" : "rounded-lg bg-surface-sunken p-5"}`}>
      {headless ? (action ? <div className="flex justify-end">{action}</div> : null) : <header className="flex flex-wrap items-start gap-3">
        <Icon name={icon} className={`mt-1 h-5 w-5 shrink-0 ${urgent ? "text-accent-default" : "text-ink-secondary"}`} />
        <div className="flex min-w-0 flex-1 flex-col">
          <h2 className="flex items-center gap-2 text-lg font-medium text-ink-primary">
            {title}
            {count ? (urgent ? <AttentionCount value={count} /> : <span className="text-sm font-normal tabular-nums text-ink-muted">{count}</span>) : null}
          </h2>
          {hint ? <p className="text-sm text-ink-secondary">{hint}</p> : null}
        </div>
        {action}
      </header>}
      {children}
    </section>
  );
}

import type { ReactNode } from "react";
import { Icon, type IconName } from "@/ui/icons";

/** Nothing here yet, or nothing found, in the middle of its place: the icon in a soft well, what it means, and the next step.
 *  `done` is the one green state: everything is handled. */
export function EmptyState({ icon, title, description, action, done = false }: { icon: IconName; title: string; description?: string; action?: ReactNode; done?: boolean }) {
  return (
    <div className="flex w-full flex-col items-center gap-2 py-5 text-center text-ink-secondary">
      <span className={`flex h-6 w-6 items-center justify-center rounded-full ${done ? "bg-status-success/10 text-status-success" : "bg-surface-sunken text-ink-secondary"}`}><Icon name={icon} className="h-4 w-4" /></span>
      <h2 className="text-xl text-ink-primary">{title}</h2>
      {description ? <p className="max-w-popover text-md text-ink-muted">{description}</p> : null}
      {action}
    </div>
  );
}

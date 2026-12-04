import type { ReactNode } from "react";

export function Card({ title, description, aside, children, bare = false, hideTitle = false }: { title: string; description?: string; aside?: ReactNode; children: ReactNode; bare?: boolean; hideTitle?: boolean }) {
  return (
    <section aria-label={hideTitle ? title : undefined} className={bare ? "py-1" : hideTitle ? "group-box group-box-whole" : "group-box"}>
      <header className={hideTitle ? "sr-only" : bare ? "mb-4 flex items-start justify-between gap-4" : "flex items-start justify-between gap-4"}>
        <div>
          <h2 className={bare ? "text-xl text-ink-primary" : "text-lg font-medium text-ink-primary"}>{title}</h2>
          {description ? <p className="mt-1 text-sm text-ink-muted">{description}</p> : null}
        </div>
        {aside}
      </header>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

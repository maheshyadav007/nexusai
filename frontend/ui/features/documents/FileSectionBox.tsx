import type { ReactNode } from "react";
import type { DocumentRow } from "@/ui/client/contracts.generated";
import { Folded } from "@/ui/features/agent/routines/DaySections";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Pressable } from "@/ui/primitives/Pressable";

/** A heading at the page's edge with its files set in under it. A folder's heading has its menu. */
export function FileSectionBox({ title, rows, count = false, first, menu = [], empty, children }: { title: string; rows: readonly DocumentRow[]; count?: boolean; first?: number; menu?: MenuItem[]; empty?: string; children: (file: DocumentRow) => ReactNode }) {
  const words = <>{title}{count ? <span className="ml-2 font-sans text-md tabular-nums text-ink-muted">{rows.length.toLocaleString()}</span> : null}</>;
  return (
    <section aria-label={title} data-testid="file-section" className="flex flex-col gap-1">
      <ContextMenu items={menu}>
        <h2 className="flex min-h-control items-center font-serif text-xl text-ink-primary">
          {menu.length ? <Pressable aria-haspopup="menu" className="-ml-2 max-w-full cursor-default truncate rounded-md px-2 py-px text-left transition-colors duration-fast hover:bg-hover">{words}</Pressable> : words}
        </h2>
      </ContextMenu>
      <div className="pl-4">
        {rows.length ? <Folded rows={rows} {...(first === undefined ? {} : { first })}>{children}</Folded> : <p className="px-3 py-2 text-md text-ink-muted">{empty}</p>}
      </div>
    </section>
  );
}

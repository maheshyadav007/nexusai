"use client";

import * as RadixContextMenu from "@radix-ui/react-context-menu";
import { ROW_SIZE } from "./rowSize";
import * as RadixMenu from "@radix-ui/react-dropdown-menu";
import { Fragment, type ReactNode } from "react";
import { Icon, type IconName } from "@/ui/icons";
import { menuHasIcons, type MenuItem } from "./menuItems";

export { menuHasIcons, type MenuItem } from "./menuItems";

// One look for every menu, dropdown or right-click: the same panel, rows, spacing and highlight.
export const MENU_PANEL = "surface-glass from-trigger z-float animate-pop-in min-w-menu-min rounded-md border border-line-subtle p-1 shadow-overlay data-[state=closed]:animate-pop-out";
const ROW = `flex cursor-default items-center ${ROW_SIZE} rounded-sm outline-none transition-colors duration-fast data-[disabled]:opacity-50 data-[highlighted]:bg-selected data-[state=open]:bg-selected`;

// Dropdown and right-click menus are the same Radix parts under two names.
type Parts = typeof RadixMenu | typeof RadixContextMenu;

function Items({ parts: P, items }: { parts: Parts; items: readonly MenuItem[] }) {
  const icons = menuHasIcons(items);
  const disabled = (item: MenuItem) => (item.disabled === undefined ? {} : { disabled: item.disabled });
  return (
    <>
      {items.map((item) => (
        <Fragment key={item.id}>
          {item.divider ? <P.Separator className="my-1 h-px bg-line-subtle" /> : null}
          {item.heading ? (
            <P.Label className="px-3 pb-1 pt-2 text-sm font-medium text-ink-muted">{item.label}</P.Label>
          ) : item.checked !== undefined ? (
            <P.CheckboxItem checked={item.checked} {...disabled(item)} onSelect={(event: Event) => { if (!icons) event.preventDefault(); item.onSelect?.(); }} className={`${ROW} text-ink-primary`}>
              {icons && item.icon ? <Icon name={item.icon} /> : (
                <span aria-hidden className={`grid h-4 w-4 shrink-0 place-items-center rounded-sm border ${item.checked ? "border-ink-primary bg-ink-primary text-ink-inverse" : "border-line-strong"}`}>
                  {item.checked ? <Icon name="check" className="h-3 w-3" /> : null}
                </span>
              )}
              <span className="flex-1">{item.label}</span>
              {icons && item.checked ? <Icon name="check" className="h-4 w-4 text-ink-primary" /> : null}
            </P.CheckboxItem>
          ) : item.items ? (
            <P.Sub>
              <P.SubTrigger {...(item.disabled === undefined && item.items.length ? {} : { disabled: Boolean(item.disabled) || !item.items.length })} className={`${ROW} text-ink-primary`}>
                {icons && item.icon ? <Icon name={item.icon} /> : null}
                <span className="flex-1">{item.label}</span>
                <Icon name="chevronRight" className="h-3 w-3 text-ink-muted" />
              </P.SubTrigger>
              <P.Portal>
                {/* Placed from the row, which sits inside the panel's padding (4) and border (1): 6 leaves
                    1px between the two panels instead of an overlap; -5 lines its first row up with this one. */}
                <P.SubContent sideOffset={6} alignOffset={-5} collisionPadding={16} className={MENU_PANEL}>
                  <Items parts={P} items={item.items} />
                </P.SubContent>
              </P.Portal>
            </P.Sub>
          ) : (
            <P.Item {...disabled(item)} onSelect={() => item.onSelect?.()} className={`${ROW} ${item.danger ? "text-status-danger" : "text-ink-primary"}`}>
              {icons && item.icon ? <Icon name={item.icon} /> : null}
              <span className="flex-1">{item.label}</span>
              {/* Shown, not read: the line is named by its words alone. */}
              {item.hint ? <span aria-hidden className="text-sm tabular-nums text-ink-muted">{item.hint}</span> : null}
            </P.Item>
          )}
        </Fragment>
      ))}
    </>
  );
}

export function Menu({ trigger, items, side = "bottom", variant = "default", label }: { trigger: ReactNode; items: readonly MenuItem[]; side?: "top" | "bottom"; variant?: "default" | "account"; label?: string }) {
  const account = variant === "account";
  return (
    <RadixMenu.Root>
      <RadixMenu.Trigger asChild>{trigger}</RadixMenu.Trigger>
      <RadixMenu.Portal>
        <RadixMenu.Content side={side} align="start" sideOffset={account ? 8 : 4} collisionPadding={account ? 8 : 16} aria-label={label} className={`${MENU_PANEL} ${account ? "account-menu" : ""}`}>
          <Items parts={RadixMenu} items={items} />
        </RadixMenu.Content>
      </RadixMenu.Portal>
    </RadixMenu.Root>
  );
}

/** The same items as a Menu, on right-click, the keyboard's menu key or a long press. One list
 *  feeds both. An item can open a list of its own beside it. */
export function ContextMenu({ items, children }: { items: readonly MenuItem[]; children: ReactNode }) {
  if (!items.length) return <>{children}</>;
  return (
    <RadixContextMenu.Root modal={false}>
      <RadixContextMenu.Trigger asChild>{children}</RadixContextMenu.Trigger>
      <RadixContextMenu.Portal>
        <RadixContextMenu.Content collisionPadding={16} className={MENU_PANEL}>
          <Items parts={RadixContextMenu} items={items} />
        </RadixContextMenu.Content>
      </RadixContextMenu.Portal>
    </RadixContextMenu.Root>
  );
}

export interface SuggestRow {
  id: string;
  icon: IconName;
  title: string;
  line?: string;
  /** What kind of thing it is, in a word, at the end of the line. */
  kind?: string;
}

/** The menu that opens while typing, for / and @: the same panel and rows as every other menu,
 *  in groups, with the chosen line washed. Keys stay in the text box, which names the active line. */
export function SuggestList({ id, label, groups, active, onPick, hint }: { id: string; label: string; groups: readonly { title: string; rows: readonly SuggestRow[] }[]; active: number; onPick: (row: SuggestRow) => void; hint: string }) {
  let index = -1;
  return (
    <div className={`${MENU_PANEL.replace("from-trigger ", "")} absolute inset-x-0 bottom-full mb-2 flex max-h-popover flex-col`}>
      <ul id={id} role="listbox" aria-label={label} className="min-h-0 flex-1 overflow-y-auto">
        {groups.filter((group) => group.rows.length).map((group) => (
          <li key={group.title} role="presentation">
            <p className="px-3 pb-1 pt-2 text-sm font-medium text-ink-muted">{group.title}</p>
            <ul role="group" aria-label={group.title}>
              {group.rows.map((row) => {
                index += 1;
                const on = index === active;
                return (
                  <li key={row.id} id={`${id}-${index}`} role="option" aria-selected={on} data-highlighted={on ? "" : undefined} onMouseDown={(event) => { event.preventDefault(); onPick(row); }} className={`${ROW} text-ink-primary`}>
                    <Icon name={row.icon} />
                    <span className="w-2/5 shrink-0 truncate">{row.title}</span>
                    <span className="min-w-0 flex-1 truncate text-sm text-ink-secondary">{row.line}</span>
                    {row.kind ? <span className="shrink-0 text-sm text-ink-muted">{row.kind}</span> : null}
                  </li>
                );
              })}
            </ul>
          </li>
        ))}
      </ul>
      <p className="px-3 pb-1 pt-2 text-sm text-ink-muted">{hint}</p>
    </div>
  );
}

"use client";

import * as RadixContextMenu from "@radix-ui/react-context-menu";
import * as RadixMenu from "@radix-ui/react-dropdown-menu";
import { Fragment, type ReactNode } from "react";
import { Icon } from "@/ui/icons";
import { menuHasIcons, type MenuItem } from "./menuItems";

export { menuHasIcons, type MenuItem } from "./menuItems";

// One look for every menu, dropdown or right-click: the same panel, rows, spacing and highlight.
export const MENU_PANEL = "surface-glass from-trigger z-float animate-pop-in min-w-56 rounded-md border border-line-subtle p-1 shadow-overlay data-[state=closed]:animate-pop-out";
const ROW = "flex cursor-default items-center gap-3 rounded-sm px-3 py-2 text-md outline-none transition-colors duration-fast data-[disabled]:opacity-50 data-[highlighted]:bg-selected data-[state=open]:bg-selected";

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
                <P.SubContent collisionPadding={16} className={MENU_PANEL}>
                  <Items parts={P} items={item.items} />
                </P.SubContent>
              </P.Portal>
            </P.Sub>
          ) : (
            <P.Item {...disabled(item)} onSelect={() => item.onSelect?.()} className={`${ROW} ${item.danger ? "text-status-danger" : "text-ink-primary"}`}>
              {icons && item.icon ? <Icon name={item.icon} /> : null}
              {item.label}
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

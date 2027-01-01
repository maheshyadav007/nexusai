"use client";

import * as RadixContextMenu from "@radix-ui/react-context-menu";
import { ROW_SIZE } from "./rowSize";
import * as RadixMenu from "@radix-ui/react-dropdown-menu";
import { Fragment, use, useCallback, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Icon, type IconName } from "@/ui/icons";
import { ChoiceMark } from "./Checkbox";
import { InDialog } from "./inDialog";
import { menuHasIcons, type MenuItem } from "./menuItems";

export { menuHasIcons, type MenuItem } from "./menuItems";

// One look for every menu, dropdown or right-click: the same panel, rows, spacing and highlight.
export const MENU_PANEL = "surface-glass from-trigger z-float animate-pop-in min-w-menu-min rounded-md border border-line-subtle p-1 shadow-overlay data-[state=closed]:animate-pop-out";
const ROW = `flex cursor-default items-center ${ROW_SIZE} rounded-sm outline-none transition-colors duration-fast data-[disabled]:opacity-50 data-[highlighted]:bg-selected data-[state=open]:bg-selected`;

// Dropdown and right-click menus are the same Radix parts under two names.
type Parts = typeof RadixMenu | typeof RadixContextMenu;

/** How far a side menu sits from its row, read from the panel the row is in (whatever the theme
 *  makes its padding and border): past the padding and border, one border's width clear of the
 *  panel, never over it; and lifted by the same, so its first row lines up with this one. */
function useSideOffsets() {
  const [offsets, setOffsets] = useState({ sideOffset: 0, alignOffset: 0 });
  const measure = useCallback((row: HTMLElement | null) => {
    const panel = row?.closest<HTMLElement>('[role="menu"]');
    if (!panel) return;
    const style = getComputedStyle(panel);
    const border = parseFloat(style.borderRightWidth);
    const next = { sideOffset: parseFloat(style.paddingRight) + border * 2, alignOffset: -(parseFloat(style.paddingTop) + parseFloat(style.borderTopWidth)) };
    // Radix calls this on every render: a new object each time would render again, forever.
    setOffsets((now) => (now.sideOffset === next.sideOffset && now.alignOffset === next.alignOffset ? now : next));
  }, []);
  return [offsets, measure] as const;
}

function SubMenu({ parts: P, item, icons }: { parts: Parts; item: MenuItem & { items: readonly MenuItem[] }; icons: boolean }) {
  const [offsets, measure] = useSideOffsets();
  return (
    <P.Sub>
      <P.SubTrigger ref={measure} {...(item.disabled === undefined && item.items.length ? {} : { disabled: Boolean(item.disabled) || !item.items.length })} className={`${ROW} text-ink-primary`}>
        {icons && item.icon ? <Icon name={item.icon} /> : null}
        <span className="flex-1">{item.label}</span>
        <Icon name="chevronRight" className="h-3 w-3 text-ink-muted" />
      </P.SubTrigger>
      <P.Portal>
        <P.SubContent {...offsets} collisionPadding={16} className={MENU_PANEL}>
          <Items parts={P} items={item.items} />
        </P.SubContent>
      </P.Portal>
    </P.Sub>
  );
}

function Segment({ parts: P, label, segment, disabled }: { parts: Parts; label: string; segment: NonNullable<MenuItem["segment"]>; disabled?: boolean }) {
  return (
    <>
      <P.Label className="px-3 pb-1 pt-2 text-sm text-ink-muted">{label}</P.Label>
      <P.RadioGroup value={segment.value} aria-label={label} className="mx-3 mb-2 inline-flex gap-px rounded-md bg-surface-sunken p-px">
        {segment.options.map((option) => (
          <P.RadioItem key={option.value} value={option.value} {...(disabled === undefined ? {} : { disabled })} onSelect={(event: Event) => { event.preventDefault(); segment.onChange(option.value); }} className="flex h-control cursor-default items-center rounded-md px-3 text-md text-ink-secondary outline-none data-[highlighted]:bg-hover data-[highlighted]:text-ink-primary data-[state=checked]:bg-selected data-[state=checked]:font-medium data-[state=checked]:text-ink-primary data-[disabled]:opacity-50">
            {option.label}
          </P.RadioItem>
        ))}
      </P.RadioGroup>
    </>
  );
}

function Items({ parts: P, items, afterClose }: { parts: Parts; items: readonly MenuItem[]; afterClose?: (run: () => void) => void }) {
  const icons = menuHasIcons(items);
  const disabled = (item: MenuItem) => (item.disabled === undefined ? {} : { disabled: item.disabled });
  return (
    <>
      {items.map((item) => (
        <Fragment key={item.id}>
          {item.divider ? <P.Separator className="my-1 h-px bg-line-subtle" /> : null}
          {item.segment ? (
            <Segment parts={P} label={item.label} segment={item.segment} {...disabled(item)} />
          ) : item.heading ? (
            <P.Label className="px-3 pb-1 pt-2 text-sm font-medium text-ink-muted">{item.label}</P.Label>
          ) : item.checked !== undefined ? (
            <P.CheckboxItem checked={item.checked} {...disabled(item)} onSelect={(event: Event) => { if (!icons) event.preventDefault(); item.onSelect?.(); }} className={`${ROW} text-ink-primary`}>
              {/* The same square tick box as everywhere: several can be ticked, so never round. */}
              {icons && item.icon ? <Icon name={item.icon} /> : <ChoiceMark multiple checked={item.checked} />}
              <span className="flex-1">{item.label}</span>
              {item.hint ? <span aria-hidden className="text-sm text-ink-muted">{item.hint}</span> : null}
              {icons && item.checked ? <Icon name="check" className="h-4 w-4 text-ink-primary" /> : null}
            </P.CheckboxItem>
          ) : item.items ? (
            <SubMenu parts={P} item={{ ...item, items: item.items }} icons={icons} />
          ) : (
            <P.Item {...disabled(item)} onSelect={() => { if (item.takesFocus && item.onSelect && afterClose) afterClose(item.onSelect); else item.onSelect?.(); }} className={`${ROW} ${item.danger ? "text-status-danger" : "text-ink-primary"}`}>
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

export function Menu({ trigger, items, side = "bottom", variant = "default", label, onOpenChange }: { trigger: ReactNode; items: readonly MenuItem[]; side?: "top" | "bottom"; variant?: "default" | "account"; label?: string; onOpenChange?: (open: boolean) => void }) {
  const account = variant === "account";
  return (
    <RadixMenu.Root {...(onOpenChange ? { onOpenChange } : {})}>
      <RadixMenu.Trigger asChild>{trigger}</RadixMenu.Trigger>
      <RadixMenu.Portal>
        <RadixMenu.Content side={side} align="start" sideOffset={account ? 8 : 4} collisionPadding={account ? 8 : 16} aria-label={label} className={`${MENU_PANEL} ${account ? "account-menu" : ""}`}>
          <Items parts={RadixMenu} items={items} />
        </RadixMenu.Content>
      </RadixMenu.Portal>
    </RadixMenu.Root>
  );
}

/** Shift F10 opens the menu where the keyboard is, as the menu key does: a Mac has no menu key, and
 *  its browser gives Shift F10 no meaning. */
function openByKey(event: KeyboardEvent<HTMLElement>) {
  if (event.key !== "F10" || !event.shiftKey || event.defaultPrevented) return;
  event.preventDefault();
  const target = event.target as HTMLElement;
  const box = target.getBoundingClientRect();
  target.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true, clientX: box.left + box.width / 2, clientY: box.top + box.height / 2 }));
}

/** The same items as a Menu, on right-click, the keyboard's menu key or a long press. One list
 *  feeds both. An item can open a list of its own beside it. */
export function ContextMenu({ items, children }: { items: readonly MenuItem[]; children: ReactNode }) {
  const inDialog = use(InDialog);
  const next = useRef<(() => void) | null>(null);
  if (!items.length) return <>{children}</>;
  return (
    <RadixContextMenu.Root modal={inDialog}>
      <RadixContextMenu.Trigger asChild onKeyDown={openByKey}>{children}</RadixContextMenu.Trigger>
      <RadixContextMenu.Portal>
        <RadixContextMenu.Content collisionPadding={16} className={MENU_PANEL} onCloseAutoFocus={(event) => {
          const run = next.current;
          next.current = null;
          if (!run) return;
          event.preventDefault();
          run();
        }}>
          <Items parts={RadixContextMenu} items={items} afterClose={(run) => { next.current = run; }} />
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

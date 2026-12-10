"use client";

import { createContext, useContext, useRef } from "react";
import type { ThreadRow } from "@/ui/client/contracts.generated";

/** The conversations of the list on screen, in its order, so the reader can go to the next one. */
export interface ListOrder { ids: readonly number[]; base: string; publish: (ids: readonly number[]) => void }

export const ListOrderContext = createContext<ListOrder | null>(null);

/** The ticked conversations, so picking up a ticked row carries all of them. */
export const PickedContext = createContext<ReadonlyMap<number, ThreadRow> | null>(null);

/** The conversations before and after this one in the list beside it, if there is a list. */
export function useNeighbours(id: number): { previous: string | null; next: string | null } {
  const order = useContext(ListOrderContext);
  const at = order?.ids.indexOf(id) ?? -1;
  if (!order || at < 0) return { previous: null, next: null };
  const href = (other: number | undefined) => (other === undefined ? null : `${order.base}/${other}`);
  return { previous: href(order.ids[at - 1]), next: href(order.ids[at + 1]) };
}

export const usePublishOrder = () => useContext(ListOrderContext)?.publish;

/** The conversation before or after the one in the address bar now, so a key pressed while the
 *  page is still changing goes from where the person is, not from the page being left. */
export function useStep(): (by: -1 | 1) => string | null {
  const order = useContext(ListOrderContext);
  const latest = useRef(order);
  latest.current = order;
  return (by) => {
    const now = latest.current;
    const id = Number(window.location.pathname.split("/").pop());
    const at = now?.ids.indexOf(id) ?? -1;
    const other = at < 0 ? undefined : now?.ids[at + by];
    return now && other !== undefined ? `${now.base}/${other}` : null;
  };
}

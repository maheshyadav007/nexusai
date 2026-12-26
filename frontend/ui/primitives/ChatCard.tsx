import type { ComponentProps, ReactNode } from "react";
import { Rise } from "./Motion";

/** The one look of a card in a chat: a tone darker than the page, no border and no shadow. White is
 *  left for where the person types. `card` holds something to read or decide; `line` is the same
 *  card once it's only one line (answered, done, waiting for its time). */
const SHAPES = { card: "flex flex-col gap-3 p-4", line: "flex min-h-control items-center gap-3 px-4 py-2 text-md" } as const;
export const chatCard = (shape: keyof typeof SHAPES = "card") => `rounded-lg bg-surface-card ${SHAPES[shape]}`;

export function ChatCard({ shape = "card", children, ...props }: { shape?: keyof typeof SHAPES; children: ReactNode } & Omit<ComponentProps<typeof Rise>, "as" | "className">) {
  return <Rise as="section" className={chatCard(shape)} {...props}>{children}</Rise>;
}

/** What it is, in the same size on every card, with one quiet line under it. */
export function ChatCardTitle({ children, detail }: { children: ReactNode; detail?: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <p className="break-words text-md font-medium text-ink-primary">{children}</p>
      {detail ? <p className="break-words text-sm text-ink-muted">{detail}</p> : null}
    </div>
  );
}

/** Its buttons: always at the left, the main one first. */
export function ChatCardActions({ children }: { children: ReactNode }) {
  return <div className="flex flex-wrap items-center gap-2 pt-1">{children}</div>;
}

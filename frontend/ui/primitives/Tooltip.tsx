"use client";

import * as RadixTooltip from "@radix-ui/react-tooltip";
import type { ReactNode } from "react";

const LOOKS = {
  label: "rounded-sm bg-surface-inverse px-2 py-1 text-sm text-ink-inverse",
  // Something to read, such as the lines a citation points to.
  card: "w-dialog max-w-full overflow-hidden rounded-lg border border-line-subtle bg-surface-raised text-ink-primary shadow-overlay",
} as const;

export function Tooltip({ content, side = "bottom", look = "label", children }: { content: ReactNode; side?: "top" | "right" | "bottom" | "left"; look?: keyof typeof LOOKS; children: ReactNode }) {
  return (
    <RadixTooltip.Provider delayDuration={300}>
      <RadixTooltip.Root>
        <RadixTooltip.Trigger asChild>{children}</RadixTooltip.Trigger>
        <RadixTooltip.Portal>
          <RadixTooltip.Content side={side} sideOffset={4} collisionPadding={16} className={`from-trigger z-float animate-pop-in data-[state=closed]:animate-pop-out ${LOOKS[look]}`}>
            {content}
          </RadixTooltip.Content>
        </RadixTooltip.Portal>
      </RadixTooltip.Root>
    </RadixTooltip.Provider>
  );
}

"use client";

import * as RadixDialog from "@radix-ui/react-dialog";
import type { ReactNode } from "react";
import { t } from "@/ui/strings";
import { InDialog } from "./inDialog";
import { IconButton } from "./IconButton";

const SHAPES = {
  dialog: { overlay: "grid grid-cols-1 place-items-center p-5", panel: "w-dialog max-w-full animate-dialog-in rounded-lg data-[state=closed]:animate-dialog-out" },
  // Held near the top, so what opens inside grows downward instead of moving the whole dialog;
  // a short window scrolls it.
  anchored: { overlay: "grid grid-cols-1 items-start justify-items-center overflow-y-auto p-5 pt-dialog-top", panel: "w-dialog max-w-full animate-dialog-in rounded-lg data-[state=closed]:animate-dialog-out" },
  // A column, so a child with min-h-0 and overflow-y-auto scrolls under a header that stays put.
  drawer: { overlay: "flex justify-end", panel: "flex h-full w-drawer max-w-full animate-drawer-in flex-col border-l data-[state=closed]:animate-drawer-out" },
  // Frosted and roomy, for what needs space: settings, and reading a document.
  palette: { overlay: "glass-backdrop bg-surface-scrim/40 flex justify-center p-5", panel: "surface-glass flex max-h-full w-palette max-w-full animate-dialog-in flex-col self-start rounded-lg border data-[state=closed]:animate-dialog-out" },
  // The backdrop does the blurring: browsers only blur what's inside the nearest layer.
  // One row as tall as the window, so a short window shrinks the panel rather than cutting it off.
  glass: { overlay: "glass-backdrop bg-surface-scrim/40 grid grid-cols-1 grid-rows-1 place-items-center p-5", panel: "surface-glass flex h-modal-height max-h-full w-modal max-w-full animate-dialog-in flex-col rounded-lg border data-[state=closed]:animate-dialog-out" },
} as const;

/** A centered dialog, or a drawer from the right edge. Focus, Escape and scroll lock come from Radix. */
/** `heading` stands where the title would, when it's more than words: a name to change in place. The
 *  title is still what the dialog is called. */
export function Dialog({ title, heading, description, trigger, shape = "dialog", bare = false, open, onOpenChange, children }: { title: string; heading?: ReactNode; description?: string; trigger?: ReactNode; shape?: keyof typeof SHAPES; bare?: boolean; open?: boolean; onOpenChange?: (open: boolean) => void; children: ReactNode }) {
  return (
    <RadixDialog.Root {...(open === undefined ? {} : { open })} {...(onOpenChange ? { onOpenChange } : {})}>
      {trigger ? <RadixDialog.Trigger asChild>{trigger}</RadixDialog.Trigger> : null}
      <RadixDialog.Portal>
        <RadixDialog.Overlay className={`dialog-overlay fixed inset-0 z-dialog animate-fade data-[state=closed]:animate-fade-out ${shape === "glass" || shape === "palette" ? "" : "bg-surface-scrim/40"} ${SHAPES[shape].overlay}`}>
          <RadixDialog.Content {...(description ? {} : { "aria-describedby": undefined })} className={`border-line-subtle ${bare ? "relative overflow-hidden" : "p-5"} text-ink-primary shadow-overlay ${shape === "glass" || shape === "palette" ? "" : "bg-surface-raised"} ${SHAPES[shape].panel}`}>
            <header className={bare ? "absolute right-5 top-5 z-float" : "mb-4 flex items-start justify-between gap-4"}>
              <div className={bare ? "sr-only" : "min-w-0 flex-1"}>
                <RadixDialog.Title className={heading ? "sr-only" : "text-lg font-medium"}>{title}</RadixDialog.Title>
                {heading}
                {description ? <RadixDialog.Description className="mt-1 text-md text-ink-muted">{description}</RadixDialog.Description> : null}
              </div>
              <RadixDialog.Close asChild>
                <IconButton icon="close" label={t("common.close")} tooltip={false} />
              </RadixDialog.Close>
            </header>
            <InDialog value>{children}</InDialog>
          </RadixDialog.Content>
        </RadixDialog.Overlay>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  );
}

"use client";

import type { ReactNode } from "react";
import { IconButton } from "@/ui/primitives/IconButton";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { PageBar } from "@/ui/primitives/Page";
import { Pressable } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";
import { BackToRoutines, RoutineColumn } from "./RoutineFrame";

/** One fact about a routine, its name in the same column its field has while it's edited. */
export function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap gap-x-3 gap-y-1">
      <dt className="w-day shrink-0 text-md text-ink-muted">{name}</dt>
      <dd className="min-w-field flex-1 whitespace-pre-wrap break-words text-md text-ink-primary">{children}</dd>
    </div>
  );
}

/** A routine or a wake-up, read: its name, its facts and what follows. Everything it can do is on
 *  its name's right-click menu; a click on the name, or the pencil, edits it in place. */
export function RoutineView({ name, items, onEdit, facts, children }: { name: string; items: MenuItem[]; onEdit?: (() => void) | undefined; facts: ReactNode; children?: ReactNode }) {
  return (
    <>
      <PageBar title={<BackToRoutines />} {...(onEdit ? { end: <IconButton icon="edit" label={t("routines.menu.edit")} onClick={onEdit} /> } : {})} />
      <RoutineColumn>
        <ContextMenu items={items}>
          <h1 className="-mx-3 rounded-md font-serif text-title text-ink-primary transition-colors duration-fast hover:bg-hover data-[state=open]:bg-hover">
            <Pressable aria-haspopup="menu" {...(onEdit ? { onClick: onEdit, title: t("routines.menu.edit") } : {})} className="w-full break-words rounded-md px-3 py-2 text-left">{name}</Pressable>
          </h1>
        </ContextMenu>
        <dl className="flex flex-col gap-4">{facts}</dl>
        {children}
      </RoutineColumn>
    </>
  );
}

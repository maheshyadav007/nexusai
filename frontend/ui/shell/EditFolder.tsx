"use client";

import type { MailCategory } from "@/ui/client/contracts.generated";
import { NewFolder } from "./NewFolder";

/** Changing a folder is the New folder dialog, filled in as the folder is. */
export function EditFolder({ category, open, onOpenChange, onRenamed }: { category: MailCategory; open: boolean; onOpenChange: (open: boolean) => void; onRenamed: (name: string) => void }) {
  return <NewFolder category={category} open={open} onOpenChange={onOpenChange} onRenamed={onRenamed} />;
}

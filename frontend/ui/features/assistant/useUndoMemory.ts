"use client";

import type { MemoryRow } from "@/ui/client/contracts.generated";
import { useRestoreMemory, useSaveMemory } from "@/ui/client/work";
import { asSave } from "./preference";

/** Takes back what an agent noted: a new note stops applying, a reworded one goes back to `before`. */
export function useUndoMemory() {
  const save = useSaveMemory();
  const restore = useRestoreMemory();
  return {
    pending: save.isPending || restore.isPending,
    failed: save.isError || restore.isError,
    undo: (item: MemoryRow, before: number | null, onDone?: () => void) => {
      const done = onDone ? { onSuccess: onDone } : {};
      if (before) restore.mutate({ id: item.id, version: item.version, to_version: before }, done);
      else save.mutate(asSave(item, "declined"), done);
    },
  };
}

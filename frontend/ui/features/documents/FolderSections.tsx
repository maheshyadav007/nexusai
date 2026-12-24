"use client";

import type { ReactNode } from "react";
import type { DocumentRow } from "@/ui/client/contracts.generated";
import { useFiles } from "@/ui/client/documents";
import { useLeadName } from "@/ui/client/home";
import { ErrorState } from "@/ui/primitives/ErrorState";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Pressable } from "@/ui/primitives/Pressable";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { TextLink } from "@/ui/primitives/TextLink";
import { t, tn } from "@/ui/strings";
import { FileSectionBox } from "./FileSectionBox";

const MOST = 5000;

/** The person's folders, each with its files, then what Posty made. */
export function FolderSections({ items, row, onNew, onUnfiled }: { items: (folder: string) => MenuItem[]; row: (file: DocumentRow) => ReactNode; onNew: () => void; onUnfiled: () => void }) {
  const agent = useLeadName();
  const filed = useFiles({ filed: true, limit: MOST });
  const made = useFiles({ source: "home", limit: MOST });
  const rest = useFiles({ filed: false, limit: 1 });
  if (filed.isError) return <ErrorState title={t("documents.error")} onRetry={() => void filed.refetch()} />;
  if (!filed.data) return <Skeleton className="h-6 w-full" />;
  const inside = Map.groupBy(filed.data.documents, (file) => file.folder ?? "");
  // One in a folder shows there, not twice.
  const makes = (made.data?.documents ?? []).filter((file) => !file.folder);
  const unfiled = rest.data?.total ?? 0;
  const quiet = "rounded-sm text-md tabular-nums text-ink-muted transition-colors duration-fast hover:text-ink-primary";
  return (
    <>
      {filed.data.folders.map((folder) => <FileSectionBox key={folder} title={folder} rows={inside.get(folder) ?? []} count menu={items(folder)} empty={t("files.folder.empty")}>{row}</FileSectionBox>)}
      {makes.length ? <FileSectionBox title={t("files.madeBy", { agent })} rows={makes} count>{row}</FileSectionBox> : null}
      <div className="flex flex-wrap gap-5">
        <Pressable onClick={onNew} className={quiet}>{t("files.menu.newFolder")}</Pressable>
        {unfiled ? <Pressable onClick={onUnfiled} className={quiet}>{tn("files.notFiled", unfiled)}</Pressable> : null}
        <TextLink href="/documents/home" className={`${quiet} no-underline`}>{t("documents.view.home")}</TextLink>
      </div>
    </>
  );
}

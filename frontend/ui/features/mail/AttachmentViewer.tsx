"use client";

import { useEffect } from "react";
import { ApiRequestError } from "@/ui/client/api";
import { useDocumentReader } from "@/ui/client/documents";
import { DocumentViewer } from "@/ui/features/documents/DocumentViewer";
import { Dialog } from "@/ui/primitives/Dialog";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t } from "@/ui/strings";

export interface OpenFile { message: number; index: number; name: string }

/** An attachment read over the conversation, with ← → through the others in the message. */
export function AttachmentViewer({ files, at, onAt, onClose }: { files: readonly OpenFile[]; at: number; onAt: (at: number) => void; onClose: () => void }) {
  const file = files[at];
  const reader = useDocumentReader(file ? { key: `m:${file.message}:${file.index}` } : {});
  const step = (by: number) => onAt((at + by + files.length) % files.length);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (files.length < 2 || (event.key !== "ArrowLeft" && event.key !== "ArrowRight")) return;
      event.preventDefault();
      step(event.key === "ArrowLeft" ? -1 : 1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  if (!file) return null;
  return (
    <Dialog title={file.name} shape="glass" open onOpenChange={(open) => (open ? null : onClose())}>
      <div className="flex min-h-0 flex-1 flex-col gap-3">
        <div className="flex shrink-0 items-center justify-between gap-2 text-sm text-ink-muted">
          <span className="tabular-nums">{files.length > 1 ? t("mail.viewer.of", { at: at + 1, count: files.length }) : ""}</span>
          <span className="flex items-center gap-1">
            {files.length > 1 ? <IconButton icon="chevronLeft" label={t("mail.viewer.previous")} onClick={() => step(-1)} /> : null}
            {files.length > 1 ? <IconButton icon="chevronRight" label={t("mail.viewer.next")} onClick={() => step(1)} /> : null}
            <a className="focus-ring rounded-sm px-2 text-md text-accent-default underline underline-offset-2" href={`/api/mail/attachment/${file.message}/${file.index}`}>{t("documents.download")}</a>
          </span>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {reader.isPending ? <Skeleton className="h-6 w-full" /> : null}
          {reader.isError ? <ErrorState title={t("documents.previewFailed")} description={reader.error instanceof ApiRequestError ? reader.error.detail.message : ""} /> : null}
          {reader.data ? <DocumentViewer reader={reader.data} /> : null}
        </div>
      </div>
    </Dialog>
  );
}

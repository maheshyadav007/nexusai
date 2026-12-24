"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback } from "react";
import { useDocuments } from "@/ui/client/documents";
import { FileView } from "./FileView";

/** A file on its own page, opened from a link somewhere else. */
export function ReaderScreen() {
  const router = useRouter();
  const params = useSearchParams();
  const folders = useDocuments({ limit: 1 }).data?.folders ?? [];
  const back = useCallback(() => router.back(), [router]);
  return <FileView fileKey={params.get("key")} path={params.get("path")} folders={folders} onBack={back} />;
}

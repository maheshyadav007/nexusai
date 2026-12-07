"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { IconButton } from "@/ui/primitives/IconButton";
import { t } from "@/ui/strings";
import { canGoBack, visit } from "./history";

/** Back to where the person was, like a browser's Back (also ⌘[ / Ctrl+[). Off on the first
 *  screen of the window, where there's nowhere to go back to. */
export function BackButton() {
  const router = useRouter();
  const path = usePathname();
  const [can, setCan] = useState(false);
  useEffect(() => {
    visit();
    setCan(canGoBack());
  }, [path]);
  return <IconButton icon="chevronLeft" label={t("nav.back")} disabled={!can} onClick={() => router.back()} />;
}

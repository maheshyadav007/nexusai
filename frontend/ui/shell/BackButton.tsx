"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { IconButton } from "@/ui/primitives/IconButton";
import { t } from "@/ui/strings";

// Screens visited in this window since it opened. Back needs one before the current one.
let visited = 0;

/** Back to where the person was, like a browser's Back (also ⌘[ / Ctrl+[). Off on the first
 *  screen of the window, where there's nowhere to go back to. */
export function BackButton() {
  const router = useRouter();
  const path = usePathname();
  const [canGoBack, setCanGoBack] = useState(false);
  useEffect(() => {
    visited += 1;
    setCanGoBack(visited > 1);
  }, [path]);
  return <IconButton icon="chevronLeft" label={t("nav.back")} disabled={!canGoBack} onClick={() => router.back()} />;
}

"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { IconButton } from "@/ui/primitives/IconButton";
import { t } from "@/ui/strings";
import { canGoBack, canGoForward, step, visit } from "./history";

/** Back to where the person was and forward again, like a browser's (also ⌘[ and ⌘]). Each is off
 *  when there's nowhere to go that way. */
export function BackForward() {
  const router = useRouter();
  const path = usePathname();
  const [can, setCan] = useState({ back: false, forward: false });
  useEffect(() => {
    visit(path);
    setCan({ back: canGoBack(), forward: canGoForward() });
  }, [path]);
  return (
    <>
      <IconButton icon="chevronLeft" label={t("nav.back")} disabled={!can.back} onClick={() => { step(-1); router.back(); }} />
      <IconButton icon="chevronRight" label={t("nav.forward")} disabled={!can.forward} onClick={() => { step(1); router.forward(); }} />
    </>
  );
}

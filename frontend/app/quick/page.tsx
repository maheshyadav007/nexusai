import type { Metadata } from "next";
import { QuickAsk } from "@/ui/features/assistant/QuickAsk";
import { QuickWindow } from "@/ui/shell/QuickWindow";
import { ErrorBoundary } from "@/ui/primitives/ErrorBoundary";
import { t } from "@/ui/strings";

export const metadata: Metadata = { title: t("quick.window") };

/** The desktop app's quick-ask box. It has a small window of its own, with no app around it. */
export default function QuickPage() {
  return (
    <QuickWindow>
      {/* Anything that breaks stays inside the box, with Try again, instead of blanking the window. */}
      <ErrorBoundary>
        <QuickAsk />
      </ErrorBoundary>
    </QuickWindow>
  );
}

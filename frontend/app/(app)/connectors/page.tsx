import { Suspense } from "react";
import { SettingsLayout } from "@/ui/features/settings/SettingsLayout";

// Connectors moved into Settings › Mail (2026-12 look). The old address shows Settings there, with
// what it names (?connector=email) open; a redirect into Settings loops when the page is reached
// from inside the app, since Settings also opens over the page.
export default function Page() {
  return (
    <Suspense>
      <SettingsLayout opening="connectors" />
    </Suspense>
  );
}

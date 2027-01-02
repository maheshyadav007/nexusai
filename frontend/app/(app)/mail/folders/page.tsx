import { Suspense } from "react";
import { SettingsLayout } from "@/ui/features/settings/SettingsLayout";

// Folders are Settings › Mail › Folders and rules (2027-01-02). The old address shows Settings there.
export default function Page() {
  return (
    <Suspense>
      <SettingsLayout opening="folders" />
    </Suspense>
  );
}

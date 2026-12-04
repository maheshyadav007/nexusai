import { Suspense } from "react";
import { HelpScreen } from "@/ui/features/help/HelpScreen";

export default function Page() {
  return (
    <Suspense>
      <HelpScreen />
    </Suspense>
  );
}

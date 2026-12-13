import { Suspense } from "react";
import { AgentsScreen } from "@/ui/features/agent/AgentsScreen";

export default function Page() {
  return (
    <Suspense>
      <AgentsScreen />
    </Suspense>
  );
}

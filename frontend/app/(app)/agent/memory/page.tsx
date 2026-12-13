import { Suspense } from "react";
import { MemoryScreen } from "@/ui/features/agent/MemoryScreen";

export default function Page() {
  return (
    <Suspense>
      <MemoryScreen />
    </Suspense>
  );
}

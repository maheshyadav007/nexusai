import { Suspense } from "react";
import { MattersScreen } from "@/ui/features/today/matters/MattersTab";

export default function MattersPage() {
  // The group shown and the chosen matter are read from the address.
  return (
    <Suspense fallback={null}>
      <MattersScreen />
    </Suspense>
  );
}

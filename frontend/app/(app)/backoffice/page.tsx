import { Suspense } from "react";
import { BackOffice } from "@/ui/features/settings/BackOffice";

export default function Page() {
  return (
    <Suspense>
      <BackOffice />
    </Suspense>
  );
}

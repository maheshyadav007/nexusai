import { redirect } from "next/navigation";

// Moved in the 2026-12 look; old links still get there.
export default function Page() {
  redirect("/settings?section=connectors");
}

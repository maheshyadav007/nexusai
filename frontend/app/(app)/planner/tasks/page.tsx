import { redirect } from "next/navigation";

/** Tasks and Reminders became To do (2026-12-24). Links kept from before still open it. */
export default function Page() {
  redirect("/planner");
}

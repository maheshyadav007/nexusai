import type { ReactNode } from "react";
import { MailWorkspace } from "@/ui/features/mail/MailWorkspace";

export default async function Layout({ params, children }: { params: Promise<{ name: string }>; children: ReactNode }) {
  const { name } = await params;
  // A folder holds what's in the inbox. Archived mail has left it, and is found in Archive and search.
  return (
    <MailWorkspace folder="inbox" category={decodeURIComponent(name)}>
      {children}
    </MailWorkspace>
  );
}

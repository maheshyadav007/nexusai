import { notFound } from "next/navigation";
import { Suspense } from "react";
import { AssistantProvider } from "@/ui/features/assistant/AssistantProvider";
import { MessagesScreen } from "@/ui/features/messages/MessagesScreen";
import { SourcePreviewProvider } from "@/ui/features/sources/SourcePreviewProvider";

// Development-only isolated surface for messenger interaction and responsive checks.
export default function GalleryMessagesPage() {
  if (process.env.NODE_ENV === "production") notFound();
  return <AssistantProvider><SourcePreviewProvider><div className="h-screen bg-surface-page"><Suspense><MessagesScreen /></Suspense></div></SourcePreviewProvider></AssistantProvider>;
}

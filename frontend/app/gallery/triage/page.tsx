"use client";

import { notFound } from "next/navigation";
import { useEffect, useState } from "react";
import demo from "@/ui/gallery/fixtures/demo.json";
import { TriageCard } from "@/ui/features/assistant/Cards";
import type { ToolPart } from "@/ui/features/assistant/parts";

const part = (input: Record<string, unknown>) => ({ type: "tool-record_triage", toolCallId: "demo", state: "output-available", input, output: "" }) as unknown as ToolPart;

// Development only: the triage card for a full judgement, a quiet one, and a learning run.
export default function GalleryTriagePage() {
  // Dates are formatted in the browser's locale, so this page renders only there.
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  if (process.env.NODE_ENV === "production") notFound();
  if (!ready) return null;
  return (
    <div className="mx-auto flex max-w-reading flex-col gap-4 p-6">
      <TriageCard part={part(demo.triage.full)} thread={1} />
      <TriageCard part={part(demo.triage.fyi)} thread={2} />
      <TriageCard part={part(demo.triage.learning)} thread={null} />
    </div>
  );
}

"use client";

import { notFound } from "next/navigation";
import { useState } from "react";
import demo from "@/ui/gallery/fixtures/demo.json";
import { AnsweredQuestion, QuestionCard } from "@/ui/features/assistant/Cards";

// Development only: the questions card with sample questions, to see every step without a model.
export default function GalleryQuestionsPage() {
  const [sent, setSent] = useState<string | null>(null);
  if (process.env.NODE_ENV === "production") notFound();
  return (
    <div className="mx-auto flex max-w-reading flex-col gap-4 p-6">
      {sent ? <AnsweredQuestion question={demo.questions.about} answer={sent} /> : <QuestionCard asker={demo.questions.asker} about={demo.questions.about} questions={demo.questions.list} onAnswer={setSent} />}
    </div>
  );
}

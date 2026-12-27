"use client";

import { useState } from "react";
import { ApiRequestError } from "@/ui/client/api";
import { useAnswerSession } from "@/ui/client/sessions";
import { useChannel, useDismissChannel } from "@/ui/client/work";
import { t } from "@/ui/strings";
import { AnsweredQuestion, QuestionCard } from "./Cards";
import { isFinished, type ToolPart } from "./parts";
import type { AskedQuestion } from "./questions";

const ANSWER_PREFIX = "They answered: ";

/** What ask_user asked: its list of questions, or the one question with its options. */
function askedQuestions(input: Record<string, unknown>, question: string, options: string[]): AskedQuestion[] {
  const listed = Array.isArray(input.questions) ? (input.questions as Record<string, unknown>[]) : [];
  if (listed.length) {
    return listed.map((item) => ({
      question: String(item.question ?? ""),
      header: String(item.header ?? ""),
      options: Array.isArray(item.options) ? item.options.map(String) : [],
      details: Array.isArray(item.details) ? item.details.map(String) : [],
      multiple: item.multiple === true,
    }));
  }
  return [{ question, options, multiple: input.multiple === true }];
}

/** A question a session waits on, with its choices. The answer goes to that session, wherever it's given. */
function OpenQuestion({ session, input, question }: { session: string; input: Record<string, unknown>; question: string }) {
  const answer = useAnswerSession();
  const channel = useChannel();
  const dismiss = useDismissChannel();
  const [said, setSaid] = useState<string | null>(null);
  if (said) return <AnsweredQuestion question={question} answer={said} />;
  const open = channel.data?.messages.find((message) => message.session === session && message.kind === "ask");
  const refused = answer.error instanceof ApiRequestError ? answer.error.detail.message : answer.error ? t("chat.question.failed") : null;
  return (
    <QuestionCard
      questions={askedQuestions(input, question, Array.isArray(input.options) ? input.options.map(String) : [])}
      {...(input.question ? { about: question } : {})}
      pending={answer.isPending}
      error={refused}
      onAnswer={(text) => answer.mutate({ id: session, answer: text }, { onSuccess: () => setSaid(text) })}
      {...(open ? { onSkip: () => dismiss.mutate(open.id) } : {})}
    />
  );
}

/** Where it was asked: the call itself. */
export function QuestionPart({ part, session }: { part: ToolPart; session: string }) {
  const input = part.input ?? {};
  const listed = Array.isArray(input.questions) ? (input.questions as { question?: unknown }[]) : [];
  const question = String(input.question || listed.map((one) => String(one.question ?? "")).join(" "));
  if (!isFinished(part)) return <OpenQuestion session={session} input={input} question={question} />;
  const output = typeof part.output === "string" ? part.output : "";
  return <AnsweredQuestion question={question} answer={output.startsWith(ANSWER_PREFIX) ? output.slice(ANSWER_PREFIX.length) : null} />;
}

/** The same question in the chat that session was started from. */
export function QuestionBack({ id, session, text, answered, answer }: { id: number; session: string | null; text: string; answered: boolean; answer: string | null }) {
  const asked = useChannel().data?.messages.find((message) => message.id === id);
  if (session && asked && !answered) return <OpenQuestion session={session} input={{ ...asked }} question={text} />;
  return <AnsweredQuestion question={text} answer={answer} />;
}

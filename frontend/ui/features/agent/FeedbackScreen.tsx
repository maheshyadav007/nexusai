"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import type { FeedbackRow, MemoryRow } from "@/ui/client/contracts.generated";
import { useAgentName, useFeedback, useMemory, useUndoFeedback } from "@/ui/client/work";
import { useDateTime } from "@/ui/client/format";
import { Badge } from "@/ui/primitives/Badge";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input } from "@/ui/primitives/Input";
import { Segmented } from "@/ui/primitives/Segmented";
import { Select } from "@/ui/primitives/Select";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Tabs } from "@/ui/primitives/Tabs";
import { TextLink } from "@/ui/primitives/TextLink";
import { t, type StringKey } from "@/ui/strings";

type Kind = "all" | "corrections" | "brief" | "replies" | "answers";
type Led = "any" | "yes" | "no";
const ANY = "any";
// A re-mark of these fields can be put back exactly as the AI had it.
export const UNDOABLE = new Set(["importance", "status", "category"]);

const kindOf = (row: FeedbackRow): Exclude<Kind, "all"> | null =>
  row.target === "thread" && (row.action === "re-marked" || row.action === "moved")
    ? "corrections"
    : row.target === "brief" || row.target === "matter"
      ? "brief"
      : row.action === "replied"
        ? "replies"
        : row.target === "memory"
          ? "answers"
          : null;

const agentOf = (row: FeedbackRow) => (row.target === "brief" || row.target === "matter" ? "daily-prep" : row.target === "thread" || row.target === "task" ? "mail" : "session");

const say = (value: unknown) => (value === null || value === undefined || value === "" ? t("feedback.none") : typeof value === "object" ? JSON.stringify(value) : String(value));

/** What the row is about, in the person's words: the email's subject, the brief line, the memory. */
function about(row: FeedbackRow, memory: readonly MemoryRow[]): string {
  const refs = row.refs as Record<string, unknown>;
  if (typeof refs.subject === "string" && refs.subject) return refs.subject;
  const added = row.new as Record<string, unknown> | null;
  if (row.target === "brief" && added && typeof added.comment === "string") return added.comment;
  if (row.target === "memory") return memory.find((item) => String(item.id) === row.target_id)?.text ?? t("feedback.about.memory");
  return t(`feedback.target.${row.target}` as StringKey);
}

/** The memory rows a feedback row became: their evidence names it. */
function ledTo(row: FeedbackRow, memory: readonly MemoryRow[]): MemoryRow[] {
  const added = row.new as Record<string, unknown> | null;
  return memory.filter((item) => (item.evidence ?? []).includes(`feedback:${row.id}`) || (added && added.memory === item.id));
}

/** Back office › Feedback: the one feedback log, newest first, with filters (IL-39).
 *  shortcut: filters run in the page on the latest 500 rows; move them into feedback.list when
 *  the log outgrows that. */
export function FeedbackScreen() {
  const feedback = useFeedback();
  const memory = useMemory();
  const undo = useUndoFeedback();
  const router = useRouter();
  const format = useDateTime();
  const name = useAgentName();
  const [kind, setKind] = useState<Kind>("all");
  const [words, setWords] = useState("");
  const [agent, setAgent] = useState(ANY);
  const [sender, setSender] = useState(ANY);
  const [account, setAccount] = useState(ANY);
  const [led, setLed] = useState<Led>("any");
  const all = useMemo(() => feedback.data?.rows ?? [], [feedback.data]);
  const remembered = memory.data?.rows ?? [];
  const undone = new Set(all.map((row) => row.undo_of).filter(Boolean));
  const rows = all.filter((row) => row.action !== "undone" && row.action !== "asked" && kindOf(row));
  const counts: Record<Kind, number> = { all: rows.length, corrections: 0, brief: 0, replies: 0, answers: 0 };
  for (const row of rows) counts[kindOf(row) as Kind] += 1;
  const lower = words.trim().toLowerCase();
  const shown = rows.filter((row) => {
    const refs = row.refs as Record<string, unknown>;
    return (
      (kind === "all" || kindOf(row) === kind) &&
      (agent === ANY || agentOf(row) === agent) &&
      (sender === ANY || refs.sender === sender) &&
      (account === ANY || row.account === account) &&
      (led === "any" || (ledTo(row, remembered).length > 0) === (led === "yes")) &&
      (!lower || about(row, remembered).toLowerCase().includes(lower))
    );
  });
  const pick = (values: Iterable<unknown>, all: string) => [{ value: ANY, label: all }, ...[...new Set([...values].filter((value): value is string => typeof value === "string" && Boolean(value)))].sort().map((value) => ({ value, label: value }))];
  // Only worth a filter with more than one account.
  const accounts = pick(rows.map((row) => row.account), t("feedback.filter.account.any"));
  const agents = [{ value: ANY, label: t("feedback.filter.agent.any") }, ...["mail", "daily-prep", "session"].map((id) => ({ value: id, label: name(id) || id }))];
  const list = (
    <div className="flex flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b border-line-subtle pb-3">
        <div className="w-field"><Input aria-label={t("feedback.search")} placeholder={t("feedback.search")} value={words} onChange={(event) => setWords(event.target.value)} /></div>
        <div className="w-field-narrow"><Select compact label={t("feedback.filter.agent")} value={agent} onChange={setAgent} options={agents} /></div>
        <div className="w-field-narrow"><Select compact label={t("feedback.filter.sender")} value={sender} onChange={setSender} options={pick(rows.map((row) => (row.refs as Record<string, unknown>).sender), t("feedback.filter.sender.any"))} /></div>
        {accounts.length > 2 ? <div className="w-field-narrow"><Select compact label={t("feedback.filter.account")} value={account} onChange={setAccount} options={accounts} /></div> : null}
        <Segmented hideLabel label={t("feedback.filter.led")} value={led} onChange={setLed} options={[{ value: "any", label: t("feedback.filter.led.any") }, { value: "yes", label: t("feedback.filter.led.yes") }, { value: "no", label: t("feedback.filter.led.no") }]} />
        <span className="ml-auto text-sm tabular-nums text-ink-muted">{t("feedback.count", { shown: shown.length, total: rows.length })}</span>
      </div>
      {feedback.isPending ? <Skeleton className="mt-3 h-6 w-full" /> : null}
      {feedback.isError ? <ErrorState title={t("feedback.error")} onRetry={() => void feedback.refetch()} /> : null}
      {undo.isError ? <ErrorState title={t("feedback.undoFailed")} description={undo.error.message} /> : null}
      {feedback.isSuccess && shown.length === 0 ? <EmptyState icon="activity" title={t("feedback.empty")} /> : null}
      {shown.length ? (
        <table aria-label={t("feedback.title")} className="w-full border-collapse text-md">
          <thead>
            <tr className="text-left text-sm text-ink-muted">
              <th scope="col" className="py-2 pr-3 font-normal">{t("feedback.col.what")}</th>
              <th scope="col" className="px-3 py-2 font-normal">{t("feedback.col.change")}</th>
              <th scope="col" className="px-3 py-2 font-normal">{t("feedback.col.where")}</th>
              <th scope="col" className="px-3 py-2 font-normal">{t("feedback.col.led")}</th>
              <th scope="col" className="px-3 py-2"><span className="sr-only">{t("feedback.col.actions")}</span></th>
            </tr>
          </thead>
          <tbody>
            {shown.map((row) => {
              const refs = row.refs as Record<string, unknown>;
              const field = typeof refs.field === "string" ? refs.field : null;
              const became = ledTo(row, remembered);
              const canUndo = row.action === "re-marked" && field !== null && UNDOABLE.has(field) && !undone.has(row.id);
              return (
                <tr key={row.id} data-testid="feedback-row" className="group border-t border-line-subtle hover:bg-hover">
                  <td className="py-2 pr-3 font-serif text-ink-primary">{about(row, remembered)}</td>
                  <td className="whitespace-nowrap px-3 py-2 text-sm text-ink-secondary">
                    {field ? t("feedback.change", { field: t(`feedback.field.${field}` as StringKey), old: say(row.old), new: say(row.new) }) : t(`feedback.action.${row.action}` as StringKey)}
                    {undone.has(row.id) ? <> · <Badge>{t("feedback.undone")}</Badge></> : null}
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 text-sm text-ink-muted opacity-0 transition-opacity duration-fast focus-within:opacity-100 group-hover:opacity-100">{t("feedback.where", { origin: t(`feedback.origin.${row.origin}` as StringKey), when: format(row.time) })}</td>
                  <td className="px-3 py-2 text-sm">
                    {became.map((item) => <TextLink key={item.id} href={`/agent/memory?agent=${encodeURIComponent(item.agent)}`}>{item.text}</TextLink>)}
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex justify-end opacity-0 transition-opacity duration-fast focus-within:opacity-100 group-hover:opacity-100">
                      {row.run ? <IconButton icon="memory" label={t("run.open")} onClick={() => router.push(`/run/${row.run}`)} /> : null}
                      {canUndo ? <IconButton icon="retry" label={t("feedback.undo")} onClick={() => undo.mutate(row)} /> : null}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      ) : null}
    </div>
  );
  const tab = (value: Kind, key: StringKey) => ({ value, label: `${t(key)} · ${counts[value]}`, content: list });
  return <Tabs label={t("feedback.kinds")} value={kind} onValueChange={(value) => setKind(value as Kind)} tabs={[tab("all", "feedback.kind.all"), tab("corrections", "feedback.kind.corrections"), tab("brief", "feedback.kind.brief"), tab("replies", "feedback.kind.replies"), tab("answers", "feedback.kind.answers")]} />;
}

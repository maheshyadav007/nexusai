"use client";

import Link from "next/link";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { MemoryRow, SaveMemory } from "@/ui/client/contracts.generated";
import { useAgentCards, useMemory, useMemoryHistory, useResolveMemory, useSaveMemory } from "@/ui/client/work";
import { useDateTime } from "@/ui/client/format";
import { Badge } from "@/ui/primitives/Badge";
import { Button } from "@/ui/primitives/Button";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input } from "@/ui/primitives/Input";
import { Pressable } from "@/ui/primitives/Pressable";
import { Popover } from "@/ui/primitives/Popover";
import { Segmented } from "@/ui/primitives/Segmented";
import { Select } from "@/ui/primitives/Select";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Switch } from "@/ui/primitives/Switch";
import { Tabs } from "@/ui/primitives/Tabs";
import { TextEditor } from "@/ui/primitives/TextView";
import { t, tn } from "@/ui/strings";

type Status = "active" | "proposed" | "declined";
type Kind = "all" | "instruction" | "fact";
const ANY = "any";
// An expiry this close counts as "expiring" in the filter.
const SOON_DAYS = 14;

export interface MemoryFilters {
  agent?: string;
  who?: string;
}

/** Every row the agents use, from the one memory table: tabs by status, filters, and the row
 *  opened beside the table. The only place rows are edited (IL-19).
 *  shortcut: filters run in the page on the whole list; move them into memory.list if memory
 *  grows past a few thousand rows. */
/** The whole window (Posty › Memory): one header row with `title`, the status tabs and Add; the
 *  filters under it; the table fills the rest and scrolls, the open row's detail beside it. */
export function MemoryTable({ initial = {}, title }: { initial?: MemoryFilters; title: ReactNode }) {
  const memory = useMemory();
  const cards = useAgentCards();
  const [status, setStatus] = useState<Status>("active");
  const [words, setWords] = useState("");
  const [kind, setKind] = useState<Kind>("all");
  const [agent, setAgent] = useState(initial.agent ?? ANY);
  const [who, setWho] = useState(initial.who ?? ANY);
  const [source, setSource] = useState(ANY);
  const [expiring, setExpiring] = useState(false);
  const [open, setOpen] = useState<number | "new" | null>(null);
  const rows = useMemo(() => memory.data?.rows ?? [], [memory.data]);
  const name = (id: string) => (id === "all" ? t("memory.agent.all") : cards.data?.cards.find((card) => card.id === id)?.name ?? id);
  const counts = { active: 0, proposed: 0, declined: 0 } as Record<Status, number>;
  for (const row of rows) counts[row.status as Status] += 1;
  const soon = Date.now() + SOON_DAYS * 86_400_000;
  const lower = words.trim().toLowerCase();
  const shown = rows.filter(
    (row) =>
      row.status === status &&
      (kind === "all" || row.kind === kind) &&
      (agent === ANY || row.agent === agent) &&
      (who === ANY || (row.who ?? []).includes(who)) &&
      (source === ANY || row.source === source) &&
      (!expiring || (row.expires_at ? Date.parse(row.expires_at) <= soon : false)) &&
      (!lower || row.text.toLowerCase().includes(lower) || (row.who ?? []).some((person) => person.includes(lower))),
  );
  const options = (values: Iterable<string>, label: (value: string) => string, all: string) => [{ value: ANY, label: all }, ...[...new Set(values)].sort().map((value) => ({ value, label: label(value) }))];
  const picked = typeof open === "number" ? rows.find((row) => row.id === open) ?? null : null;
  const detail = open === "new" ? <Detail key="new" row={null} onClose={() => setOpen(null)} /> : picked ? <Detail key={picked.id} row={picked} onClose={() => setOpen(null)} /> : null;
  const filtered = kind !== "all" || agent !== ANY || who !== ANY || source !== ANY || expiring;
  // Search, then the rest of the filters behind one button, as the mail list does: the header stays
  // one row (2026-12-14). The button looks pressed while any filter is on.
  const tools = (
    <>
      <div className="w-field"><Input aria-label={t("memory.search")} placeholder={t("memory.search")} value={words} onChange={(event) => setWords(event.target.value)} /></div>
      <Popover label={t("memory.filter")} trigger={<IconButton icon="filter" label={t("memory.filter")} className={filtered ? "bg-selected text-ink-primary" : ""} />}>
        <div className="flex flex-col gap-3 p-3">
          <Segmented hideLabel label={t("memory.filter.kind")} value={kind} onChange={setKind} options={[{ value: "all", label: t("memory.filter.kind.all") }, { value: "instruction", label: t("memory.kind.instructions") }, { value: "fact", label: t("memory.kind.facts") }]} />
          <Select label={t("memory.filter.agent")} value={agent} onChange={setAgent} options={options(rows.map((row) => row.agent), name, t("memory.filter.agent.any"))} />
          <Select label={t("memory.filter.who")} value={who} onChange={setWho} options={options(rows.flatMap((row) => row.who ?? []), (value) => value, t("memory.filter.who.any"))} />
          <Select label={t("memory.filter.source")} value={source} onChange={setSource} options={options(rows.map((row) => row.source), (value) => value, t("memory.filter.source.any"))} />
          <Switch label={t("memory.filter.expiring")} checked={expiring} onChange={setExpiring} />
          <p className="text-sm tabular-nums text-ink-muted">{t("memory.count", { shown: shown.length, total: counts[status] })}</p>
        </div>
      </Popover>
      <IconButton icon="add" label={t("memory.new")} onClick={() => setOpen("new")} />
    </>
  );
  const table = (
    <div className="flex min-h-0 flex-1">
    <div className="fill-column min-w-0">
      <div className="quiet-scroll min-h-0 flex-1 overflow-auto px-6">
      {memory.isPending ? <Skeleton className="mt-3 h-6 w-full" /> : null}
      {memory.isError ? <ErrorState title={t("memory.error")} onRetry={() => void memory.refetch()} /> : null}
      {memory.isSuccess && shown.length === 0 ? <EmptyState icon="memory" title={t(status === "proposed" ? "memory.empty.proposed" : "memory.empty")} /> : null}
      {shown.length ? (
        <table aria-label={t("memory.title")} className="w-full border-collapse text-md">
          <thead>
            <tr className="sticky top-0 bg-surface-page text-left text-sm text-ink-muted">
              <th scope="col" className="py-2 pr-3 font-normal">{t("memory.col.text")}</th>
              <th scope="col" className="px-3 py-2 font-normal">{t("memory.col.kind")}</th>
              <th scope="col" className="px-3 py-2 font-normal">{t("memory.col.for")}</th>
              <th scope="col" className="px-3 py-2 font-normal">{status === "proposed" ? t("memory.col.why") : t("memory.col.from")}</th>
              <th scope="col" className="px-3 py-2"><span className="sr-only">{t("memory.col.actions")}</span></th>
            </tr>
          </thead>
          <tbody>
            {shown.map((row) => (
              <Line key={row.id} row={row} agentName={name(row.agent)} selected={open === row.id} onOpen={() => setOpen(open === row.id ? null : row.id)} />
            ))}
          </tbody>
        </table>
      ) : null}
      </div>
    </div>
    {detail}
    </div>
  );
  const tab = (value: Status, label: string) => ({ value, label: `${label} · ${counts[value]}`, content: table });
  return (
    <Tabs
      fill
      label={t("memory.status")}
      value={status}
      onValueChange={(value) => { setStatus(value as Status); setOpen(null); }}
      tabs={[tab("active", t("memory.status.active")), tab("proposed", t("memory.status.proposed")), tab("declined", t("memory.status.declined"))]}
      bar={{ lead: title, end: tools }}
    />
  );
}

function Line({ row, agentName, selected, onOpen }: { row: MemoryRow; agentName: string; selected: boolean; onOpen: () => void }) {
  const decide = useResolveMemory();
  const save = useSaveMemory();
  const format = useDateTime();
  const scope = [agentName, ...(row.who ?? [])].join(" · ");
  return (
    <tr data-testid="memory-row" className={`group border-t border-line-subtle ${selected ? "bg-selected" : "hover:bg-hover"}`}>
      <td className="py-2 pr-3">
        <Pressable aria-expanded={selected} onClick={onOpen} className="w-full rounded-sm text-left font-serif text-ink-primary">{row.text}</Pressable>
      </td>
      <td className="px-3 py-2"><Badge>{t(row.kind === "fact" ? "memory.kind.fact" : "memory.kind.instruction")}</Badge></td>
      <td className="px-3 py-2 text-sm text-ink-secondary">{scope}</td>
      <td className="px-3 py-2 text-sm text-ink-muted opacity-0 transition-opacity duration-fast focus-within:opacity-100 group-hover:opacity-100">
        {row.status === "proposed" ? (row.evidence?.length ? tn("memory.why.evidence", row.evidence.length) : row.source) : [row.source, format(row.updated), row.expires_at ? t("memory.until", { when: format(row.expires_at) }) : null, t("memory.version", { n: row.version })].filter(Boolean).join(" · ")}
      </td>
      <td className="px-3 py-2">
        {row.status === "proposed" ? (
          <div className="flex justify-end gap-2">
            <Button variant="primary" loading={decide.isPending} onClick={() => decide.mutate({ id: row.id, answer: "yes" })}>{t("memory.useIt")}</Button>
            <Button onClick={() => decide.mutate({ id: row.id, answer: "no" })}>{t("memory.no")}</Button>
          </div>
        ) : (
          <div className="flex justify-end gap-1 opacity-0 transition-opacity duration-fast focus-within:opacity-100 group-hover:opacity-100">
            <IconButton icon="edit" label={t("memory.edit")} onClick={onOpen} />
            {row.status === "active" ? (
              <IconButton icon="stop" label={t("memory.stop")} onClick={() => save.mutate(keepAs(row, { status: "declined" }))} />
            ) : (
              <IconButton icon="retry" label={t("memory.resume")} onClick={() => save.mutate(keepAs(row, { status: "active" }))} />
            )}
          </div>
        )}
      </td>
    </tr>
  );
}

const keepAs = (row: MemoryRow, changes: Partial<SaveMemory>): SaveMemory => ({ id: row.id, version: row.version, kind: row.kind, text: row.text, agent: row.agent, account: row.account ?? null, who: row.who ?? [], expires_at: row.expires_at ?? null, ...changes });

/** One row opened: its text edited in place, what it applies to, what it came from, its versions. */
function Detail({ row, onClose }: { row: MemoryRow | null; onClose: () => void }) {
  const save = useSaveMemory();
  const cards = useAgentCards();
  const memory = useMemory();
  const replacement = row?.replaced_by ? memory.data?.rows?.find((item) => item.id === row.replaced_by) : undefined;
  const [text, setText] = useState(row?.text ?? "");
  const [kind, setKind] = useState<"instruction" | "fact">(row?.kind === "instruction" ? "instruction" : "fact");
  const [agent, setAgent] = useState(row?.agent ?? "all");
  useEffect(() => setText(row?.text ?? ""), [row?.text]);
  const changed = row ? text !== row.text || kind !== row.kind || agent !== row.agent : Boolean(text.trim());
  const keep = () =>
    save.mutate(row ? keepAs(row, { text, kind, agent }) : { text, kind, agent }, { onSuccess: () => (row ? undefined : onClose()) });
  const agents = [{ value: "all", label: t("memory.agent.all") }, ...(cards.data?.cards ?? []).filter((card) => card.kind !== "yours").map((card) => ({ value: card.id, label: card.name }))];
  return (
    <section data-testid="memory-detail" aria-label={row ? t("memory.detail") : t("memory.new")} className="quiet-scroll flex w-drawer shrink-0 flex-col gap-4 overflow-y-auto border-l border-line-subtle p-4">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1"><TextEditor rows={3} label={t("memory.col.text")} value={text} onChange={setText} /></div>
        <IconButton icon="close" label={t("memory.close")} onClick={onClose} />
      </div>
      <div className="flex flex-col gap-2 text-md">
        <Fact label={t("memory.col.kind")}><Segmented hideLabel label={t("memory.col.kind")} value={kind} onChange={setKind} options={[{ value: "instruction", label: t("memory.kind.instruction") }, { value: "fact", label: t("memory.kind.fact") }]} /></Fact>
        <Fact label={t("memory.col.for")}><div className="w-field-narrow"><Select label={t("memory.col.for")} value={agent} onChange={setAgent} options={agents} /></div></Fact>
        {row?.who?.length ? <Fact label={t("memory.about")}>{row.who.join(", ")}</Fact> : null}
        {row?.account ? <Fact label={t("memory.account")}>{row.account}</Fact> : null}
        {row?.expires_at ? <Fact label={t("memory.until.label")}>{new Date(row.expires_at).toLocaleDateString()}</Fact> : null}
        {replacement ? <Fact label={t("memory.replacedBy")}>{replacement.text}</Fact> : null}
      </div>
      {row?.evidence?.length ? <Evidence items={row.evidence} /> : null}
      {row ? <Versions id={row.id} /> : null}
      {save.isError ? <ErrorState title={t("memory.saveFailed")} description={save.error.message} /> : null}
      <div className="flex gap-2">
        <Button variant="primary" disabled={!changed} loading={save.isPending} onClick={keep}>{t("settings.save")}</Button>
        {row?.status === "active" ? <Button loading={save.isPending} onClick={() => save.mutate(keepAs(row, { status: "declined" }), { onSuccess: onClose })}>{t("memory.stop")}</Button> : null}
      </div>
    </section>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 py-1">
      <span className="text-ink-muted">{label}</span>
      <span className="min-w-0 text-ink-primary">{children}</span>
    </div>
  );
}

function Evidence({ items }: { items: readonly string[] }) {
  return (
    <div className="flex flex-col gap-1">
      <h3 className="text-sm text-ink-muted">{t("memory.from")}</h3>
      <ul className="flex flex-col gap-1 text-md text-ink-secondary">
        {items.map((item) => {
          // Night shift names the chat the words are from, so they open it.
          const [, session, words] = /^chat:([\w-]+)#\d+ ([\s\S]+)$/.exec(item) ?? [];
          return (
            <li key={item}>
              {session ? <Link href={`/agent/sessions/${session}`} className="underline underline-offset-2">“{words}”</Link> : /^feedback:/.test(item) ? t("memory.from.feedback") : `“${item}”`}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function Versions({ id }: { id: number }) {
  const history = useMemoryHistory(id);
  const format = useDateTime();
  const versions = history.data?.versions ?? [];
  if (versions.length < 2) return null;
  return (
    <div className="flex flex-col gap-1">
      <h3 className="text-sm text-ink-muted">{t("memory.versions")}</h3>
      <ul className="flex flex-col gap-1 text-md">
        {versions.map((version) => (
          <li key={version.version} className="flex flex-col">
            <span className="break-words text-ink-primary">{t("memory.version", { n: version.version })} · {version.text}</span>
            <span className="text-sm text-ink-muted">{version.source} · {format(version.updated)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

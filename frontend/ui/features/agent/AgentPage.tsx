"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import type { AgentPart, MailPreview, RunView } from "@/ui/client/contracts.generated";
import { useDateTime } from "@/ui/client/format";
import { useThreads } from "@/ui/client/mail";
import { useAgentCards, useAgentPreview, useEditPart, usePartVersions, useRestorePart, useRuns, useRunView, useUndo } from "@/ui/client/work";
import { MailLearning } from "@/ui/features/agent/AgentKnows";
import { Markdown } from "@/ui/features/assistant/Markdown";
import { AgentDetail } from "@/ui/features/agent/TeamScreens";
import { MailAgentCard } from "@/ui/features/settings/AgentRunSettings";
import { Badge } from "@/ui/primitives/Badge";
import { Button } from "@/ui/primitives/Button";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { ExpandRow } from "@/ui/primitives/ExpandRow";
import { IconButton } from "@/ui/primitives/IconButton";
import { Mascot } from "@/ui/primitives/Mascot";
import { Pressable } from "@/ui/primitives/Pressable";
import { Segmented } from "@/ui/primitives/Segmented";
import { Select } from "@/ui/primitives/Select";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Tabs } from "@/ui/primitives/Tabs";
import { TextLink } from "@/ui/primitives/TextLink";
import { TextEditor, TextView } from "@/ui/primitives/TextView";
import { t, tn, type PluralKey, type StringKey } from "@/ui/strings";

const PROMPT_ONLY = "prompt";
const LATEST = "latest";
const BUILT_IN = "built-in";
// Parts inside the Mail agent's task, shown with the email rather than as a layer of their own.
const IN_TASK = new Set(["addressed-alone", "names-you", "starred", "marked-important", "writing-samples"]);
// What every run gets, whatever the email: all that "Prompt only" shows.
const FIXED = new Set(["system", "conversation", "who-you-are", "role", "routine", "know-how", "instructions"]);
type Editable = "role" | "know-how";

const partName = (name: string) => t(`agentPage.part.${name}` as StringKey);
const textOf = (part: AgentPart, preview: MailPreview) => (IN_TASK.has(part.name) ? preview.given : preview.layers.find((layer) => layer.name === part.layer)?.text ?? "");

/** One agent's page (IL-2, 3, 4, 6, 7, 8, 9): its parts as fed, its runs, its memory, its settings.
 *  Full page at /agent/<id>, or beside the Agents chart with onClose. */
export function AgentPage({ id, onClose, opening = "parts" }: { id: string; onClose?: () => void; opening?: string }) {
  const cards = useAgentCards();
  const card = cards.data?.cards.find((item) => item.id === id);
  const threads = useThreads("inbox", null);
  const [thread, setThread] = useState(PROMPT_ONLY);
  const [tab, setTab] = useState(opening);
  const router = useRouter();
  const mail = card?.id === "mail";
  // The page's own title on the full page; a heading inside the Agents chart.
  const Heading = onClose ? "h2" : "h1";
  if (cards.isPending) return <Skeleton className="h-6 w-full" />;
  if (!card) return <EmptyState icon="agent" title={t("agentPage.unknown")} />;
  const samples = (threads.data?.pages.flatMap((page) => page.threads) ?? []).slice(0, 20);
  const compact = Boolean(onClose);
  // Beside the chart each tab pads and scrolls itself under the one header row.
  const pane = (content: React.ReactNode, scroll = true) => (compact ? <div className={scroll ? "quiet-scroll min-h-0 flex-1 overflow-y-auto px-6 py-4" : "fill-column px-6 pt-3"}>{content}</div> : content);
  const picker = <Select compact label={t("agentPage.sample")} value={thread} onChange={setThread} options={[{ value: PROMPT_ONLY, label: t("agentPage.sample.promptOnly") }, { value: LATEST, label: t("agentPage.sample.latest") }, ...samples.map((row) => ({ value: String(row.id), label: row.subject || t("mail.noSubject") }))]} />;
  const tabs = [
    { value: "parts", label: t("agentPage.tab.prompt"), content: pane(<Parts compact={compact} agent={id} only={thread === PROMPT_ONLY} thread={thread === PROMPT_ONLY || thread === LATEST ? null : Number(thread)} picker={picker} />, false) },
    { value: "runs", label: t("agentPage.tab.runs"), content: pane(<Runs compact={compact} agent={id} />) },
    { value: "settings", label: t("agentPage.tab.settings"), content: pane(<div className="flex flex-col gap-6"><AgentDetail card={card} />{mail ? <><MailAgentCard /><MailLearning /></> : null}</div>) },
  ];
  if (compact) {
    return (
      <div data-testid="agent-page" className="fill-column min-w-0">
        <Tabs
          fill
          label={t("agentPage.tabs")}
          value={tab}
          onValueChange={setTab}
          tabs={tabs}
          bar={{
            lead: (
              // The chart beside it shows the @handle, so the name has the room.
              <Heading title={card.name} className="min-w-0 truncate font-serif text-xl text-ink-primary">{card.name}</Heading>
            ),
            end: (
              <>
                <IconButton icon="openFull" label={t("agentPage.openFull")} onClick={() => router.push(`/agent/${encodeURIComponent(id)}`)} />
                <IconButton icon="close" label={t("agentPage.close")} onClick={onClose} />
              </>
            ),
          }}
        />
      </div>
    );
  }
  return (
    <div data-testid="agent-page" className="flex min-w-0 flex-col gap-4">
      <header className="flex items-start gap-3">
        <Mascot seed={card.mascot.seed} shape={card.mascot.style} name={card.name} />
        <div className="flex min-w-0 flex-1 flex-col">
          <Heading className="font-serif text-xl text-ink-primary">{card.name}</Heading>
          <span className="text-sm text-ink-muted">{[`@${card.handle}`, card.role].filter(Boolean).join(" · ")}</span>
        </div>
      </header>
      <Tabs label={t("agentPage.tabs")} value={tab} onValueChange={setTab} tabs={tabs} />
    </div>
  );
}

// The model's rough count: about four characters to a token, shown short ("1.3k").
const short = new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 });
const tokensOf = (text: string) => (text ? short.format(Math.ceil(text.length / 4)) : "");

/** The Prompt tab (IL-2): the prompt top to bottom as one text, as the agent gets it. It opens on
 *  what every run gets; picking an email adds that email's parts. The outline beside it jumps. */
function Parts({ agent, thread, only, picker, compact }: { agent: string; thread: number | null; only: boolean; picker: React.ReactNode; compact: boolean }) {
  const preview = useAgentPreview(agent, thread);
  const [editing, setEditing] = useState<Editable | null>(null);
  const [view, setView] = useState<"preview" | "code">("preview");
  const [here, setHere] = useState<string | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  if (preview.isPending) return <Skeleton className="h-6 w-full" />;
  if (preview.isError || !preview.data) return <ErrorState title={t("agentPage.parts.error")} onRetry={() => void preview.refetch()} />;
  const data = preview.data;
  const parts = data.parts ?? [];
  const on = parts.filter((part) => part.on);
  const off = parts.filter((part) => !part.on);
  const filled = on.filter((part) => IN_TASK.has(part.name) || textOf(part, data) || part.edited);
  const empty = on.filter((part) => !filled.includes(part));
  const fixed = filled.filter((part) => FIXED.has(part.name));
  const perEmail = filled.filter((part) => !FIXED.has(part.name));
  // Parts inside the task (starred, names you, …) travel with the email, so they jump to it.
  const layers = (only ? fixed : filled).filter((part) => !IN_TASK.has(part.name));
  const task = !only && (data.given || perEmail.some((part) => IN_TASK.has(part.name)));
  const anchor = (name: string) => `prompt-${agent}-${name}`;
  const keys = [...layers.map((part) => part.name), ...(task ? ["given"] : [])];
  const current = here && keys.includes(here) ? here : keys[0];
  const tokens = only ? Math.ceil(fixed.reduce((sum, part) => sum + textOf(part, data).length, 0) / 4) : data.approx_tokens;
  const jump = (key: string) => document.getElementById(anchor(key))?.scrollIntoView({ block: "start", behavior: "smooth" });
  const pick = (part: AgentPart) => {
    if (part.editable && !compact) setEditing(part.name as Editable);
    jump(IN_TASK.has(part.name) ? "given" : part.name);
  };
  // The outline follows the reading: the last part whose top has scrolled past.
  const follow = () => {
    const top = scroller.current?.getBoundingClientRect().top ?? 0;
    const passed = keys.filter((key) => (document.getElementById(anchor(key))?.getBoundingClientRect().top ?? Infinity) - top <= 8);
    setHere(passed.at(-1) ?? keys[0] ?? null);
  };
  const entry = (part: AgentPart) => {
    const key = IN_TASK.has(part.name) ? "given" : part.name;
    return (
      <li key={part.name}>
        <Pressable data-testid="agent-part" aria-current={current === key && !IN_TASK.has(part.name) ? "location" : undefined} onClick={() => pick(part)} className={`flex w-full flex-wrap items-baseline gap-x-1 rounded-md px-2 py-1 text-left text-sm leading-snug ${current === key && !IN_TASK.has(part.name) ? "bg-surface-raised font-medium text-ink-primary shadow-raised" : "text-ink-secondary hover:bg-hover"}`}>
          <span>{partName(part.name)}</span>
          {part.edited ? <span className="text-xs font-normal text-ink-muted">{t("agentPage.edited")}</span> : null}
        </Pressable>
      </li>
    );
  };
  const body = (text: string) => (view === "preview" ? <Markdown text={text} /> : <pre className="whitespace-pre-wrap font-mono text-sm text-ink-secondary">{text}</pre>);
  const section = (key: string, text: string, part?: AgentPart) => (
    <section key={key} id={anchor(key)} data-testid="prompt-part" data-part={key} className="scroll-mt-2 border-b border-line-subtle py-4 last:border-b-0">
      {editing === part?.name && part ? <PartEditor key={`${agent}:${part.name}`} agent={agent} part={part.name as Editable} /> : body(text)}
    </section>
  );
  return (
    <div className="fill-column">
      {/* The outline's and the prompt's headings are h3; on its own page an h2 sits above them. */}
      {compact ? null : <h2 className="sr-only">{t("agentPage.tab.prompt")}</h2>}
      <div className="flex items-center gap-2 border-b border-line-subtle pb-3">
        <span className="shrink-0 text-sm font-medium tabular-nums text-ink-primary">{t("agentPage.tokens", { count: tokens })}</span>
        <span className="flex-1" />
        <Segmented label={t("agentPage.view")} hideLabel value={view} onChange={setView} options={[{ value: "preview", label: t("agentPage.view.preview"), icon: "eye" }, { value: "code", label: t("agentPage.view.code"), icon: "fileCode" }]} />
        <div className="w-field min-w-0">{picker}</div>
      </div>
      <div className="flex min-h-0 flex-1">
        <nav aria-label={t("agentPage.parts.on")} className="quiet-scroll w-field-narrow shrink-0 overflow-y-auto border-r border-line-subtle py-3 pr-2">
          <ul className="flex flex-col">{fixed.map(entry)}</ul>
          {only ? (
            <p className="px-2 pt-3 text-xs text-ink-muted">{t("agentPage.parts.pickEmail")}</p>
          ) : (
            <>
              {perEmail.length || task ? <h3 className="px-2 pt-3 text-xs text-ink-muted">{t("agentPage.parts.thisEmail")}</h3> : null}
              <ul className="flex flex-col">
                {perEmail.map(entry)}
                {task ? (
                  <li>
                    <Pressable data-testid="agent-part" aria-current={current === "given" ? "location" : undefined} onClick={() => jump("given")} className={`w-full rounded-md px-2 py-1 text-left text-sm ${current === "given" ? "bg-surface-raised font-medium text-ink-primary shadow-raised" : "text-ink-secondary hover:bg-hover"}`}>{t("agentPage.part.given")}</Pressable>
                  </li>
                ) : null}
              </ul>
              {empty.length || off.length ? (
                <details className="pt-3">
                  <summary className="focus-ring cursor-pointer rounded-md px-2 py-1 text-xs text-ink-muted hover:bg-hover">{[empty.length ? tn("agentPage.parts.emptyCount", empty.length) : "", off.length ? tn("agentPage.parts.offCount", off.length) : ""].filter(Boolean).join(" · ")}</summary>
                  <ul aria-label={t("agentPage.parts.off")} className="flex flex-col px-2 text-xs text-ink-muted">{[...empty, ...off].map((part) => <li key={part.name}>{partName(part.name)}</li>)}</ul>
                </details>
              ) : null}
            </>
          )}
        </nav>
        <div ref={scroller} onScroll={follow} data-testid="agent-prompt" className="quiet-scroll min-h-0 min-w-0 flex-1 overflow-y-auto pl-5">
          {layers.map((part) => section(part.name, textOf(part, data), part))}
          {task ? section("given", data.given) : null}
          <p className="mb-5 pb-7 pt-4 text-sm text-ink-muted">{t("agentPage.parts.note")}</p>
        </div>
      </div>
    </div>
  );
}

/** Role and know-how in your words (IL-3); every saved version, Built-in last (IL-4). */
function PartEditor({ agent, part }: { agent: string; part: Editable }) {
  const versions = usePartVersions(agent, part);
  const edit = useEditPart();
  const restore = useRestorePart();
  const format = useDateTime();
  const live = versions.data?.versions.find((version) => version.live);
  const [draft, setDraft] = useState<string | null>(null);
  useEffect(() => setDraft(null), [live?.id, live?.text]);
  if (versions.isPending) return <Skeleton className="h-6 w-full" />;
  if (versions.isError || !live) return <ErrorState title={t("agentPage.parts.error")} onRetry={() => void versions.refetch()} />;
  const text = draft ?? live.text;
  const label = (version: typeof live) => (version.id === null ? t("agentPage.builtIn") : t("agentPage.version", { by: version.by, when: version.time ? format(version.time) : "" }));
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="w-field">
          <Select compact label={t("agentPage.versions")} value={live.id === null ? BUILT_IN : String(live.id)} onChange={(value) => restore.mutate({ agent, part, version: value === BUILT_IN ? null : Number(value) })} options={versions.data.versions.map((version) => ({ value: version.id === null ? BUILT_IN : String(version.id), label: label(version) }))} />
        </div>
        {live.id !== null ? <Badge>{t("agentPage.edited")}</Badge> : null}
      </div>
      <TextEditor label={partName(part)} value={text} onChange={setDraft} rows={12} />
      {edit.isError ? <ErrorState title={t("agentPage.saveFailed")} description={edit.error.message} /> : null}
      <div className="flex items-center gap-3">
        <Button variant="primary" disabled={draft === null || draft.trim() === live.text.trim() || !draft.trim()} loading={edit.isPending} onClick={() => edit.mutate({ agent, part, text: text.trim() })}>{t("agentPage.save")}</Button>
        <span className="ml-auto text-sm text-ink-muted">{t("agentPage.nextRun")}</span>
      </div>
    </div>
  );
}

function Runs({ agent, compact }: { agent: string; compact: boolean }) {
  const runs = useRuns(agent);
  const format = useDateTime();
  const [open, setOpen] = useState<number | null>(null);
  const turn = open ?? (Number(runs.data?.runs[0]?.id.replace("run-", "") ?? NaN) || null);
  const view = useRunView(turn);
  if (runs.isPending) return <Skeleton className="h-6 w-full" />;
  if (runs.isError) return <ErrorState title={t("agentPage.runs.error")} onRetry={() => void runs.refetch()} />;
  if (!runs.data.runs.length) return <EmptyState icon="activity" title={t("agentPage.runs.empty")} />;
  return (
    <div className={compact ? "flex flex-col gap-4" : "flex flex-wrap items-start gap-4"}>
      <ul aria-label={t("agentPage.tab.runs")} className={`flex flex-col ${compact ? "w-full" : "w-field"}`}>
        {runs.data.runs.map((run) => {
          const id = Number(run.id.replace("run-", ""));
          return (
            <li key={run.id}>
              <Pressable aria-pressed={turn === id} data-testid="agent-run" onClick={() => setOpen(id)} className={`flex w-full flex-col rounded-md px-2 py-1 text-left hover:bg-hover ${turn === id ? "bg-selected" : ""}`}>
                <span className="truncate text-md text-ink-primary">{run.name.replace(/^[^:]*:\s*/, "") || t("agentPage.run.untitled")}</span>
                <span className="text-sm tabular-nums text-ink-muted">{format(run.time)}</span>
              </Pressable>
            </li>
          );
        })}
      </ul>
      <div className="min-w-0 flex-1">
        {view.isPending ? <Skeleton className="h-6 w-full" /> : view.isError ? <ErrorState title={t("agentPage.runs.error")} onRetry={() => void view.refetch()} /> : view.data ? <RunDetail view={view.data} /> : null}
      </div>
    </div>
  );
}

/** The run view (IL-7, IL-8, IL-9): what it decided and why, the memory it had, what it changed. */
export function RunDetail({ view }: { view: RunView }) {
  const undo = useUndo();
  const rows = (key: PluralKey, items: RunView["pushed"] = [], muted = false) =>
    items.length ? (
      <section className="flex flex-col gap-1">
        <h2 className="text-sm text-ink-muted">{tn(key, items.length)}</h2>
        <ul className="flex flex-col gap-1">
          {items.map((item) => (
            <li key={item.id} className={`flex items-baseline gap-2 text-md ${muted ? "text-ink-muted" : "text-ink-primary"}`}>
              <Badge>{t(`memory.kind.${item.kind}` as StringKey)}</Badge>
              <TextLink href="/agent/memory">{item.text}</TextLink>
            </li>
          ))}
        </ul>
      </section>
    ) : null;
  return (
    <div data-testid="run-view" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <p className="font-serif text-lg text-ink-primary">{view.decided || t("agentPage.run.noDecision")}</p>
        {view.reason ? <p className="border-l border-line-strong pl-3 text-md text-ink-secondary">{view.reason}</p> : null}
      </div>
      {view.matched?.length ? <p className="text-sm text-ink-muted">{t("agentPage.run.matched", { words: view.matched.join(", ") })}</p> : null}
      {rows("agentPage.run.pushed", view.pushed)}
      {rows("agentPage.run.pulled", view.pulled)}
      {rows("agentPage.run.cut", view.cut, true)}
      {view.changes?.length ? (
        <section className="flex flex-col gap-1">
          <h2 className="text-sm text-ink-muted">{t("agentPage.run.changed")}</h2>
          <ul className="flex flex-col gap-1">
            {view.changes.map((change, index) => (
              <li key={`${change.tool}-${index}`} className="flex items-center gap-2 text-md text-ink-primary">
                <span className="min-w-0 flex-1 break-words">{change.detail}</span>
                {change.status === "undone" ? <Badge>{t("agentPage.run.undone")}</Badge> : null}
                {change.undoable && change.activity !== null && change.activity !== undefined && change.status !== "undone" ? (
                  <Button variant="quiet" loading={undo.isPending} onClick={() => undo.mutate(change.activity as number)}>{t("agentPage.run.undo")}</Button>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {view.layers?.length ? (
        <ExpandRow label={t("agentPage.run.prompt")} title={t("agentPage.run.prompt")} variant="plain">
          <div className="flex flex-col gap-2">
            {view.layers.map((layer, index) => <TextView key={`${layer.name}-${index}`} title={layer.name} text={layer.text} />)}
          </div>
        </ExpandRow>
      ) : null}
    </div>
  );
}

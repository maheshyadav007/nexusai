"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { AgentPart, MailPreview, RunView } from "@/ui/client/contracts.generated";
import { useDateTime } from "@/ui/client/format";
import { useThreads } from "@/ui/client/mail";
import { useAgentCards, useAgentPreview, useEditPart, usePartVersions, useRestorePart, useRuns, useRunView, useTryAgent, useUndo } from "@/ui/client/work";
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

const LATEST = "latest";
const BUILT_IN = "built-in";
// Parts inside the Mail agent's task, shown with the email rather than as a layer of their own.
const IN_TASK = new Set(["addressed-alone", "names-you", "starred", "marked-important", "writing-samples"]);
type Editable = "role" | "know-how";

const partName = (name: string) => t(`agentPage.part.${name}` as StringKey);
const textOf = (part: AgentPart, preview: MailPreview) => (IN_TASK.has(part.name) ? preview.given : preview.layers.find((layer) => layer.name === part.layer)?.text ?? "");

/** One agent's page (IL-2, 3, 4, 6, 7, 8, 9): its parts as fed, its runs, its memory, its settings.
 *  Full page at /agent/<id>, or beside the Agents chart with onClose. */
export function AgentPage({ id, onClose, opening = "parts" }: { id: string; onClose?: () => void; opening?: string }) {
  const cards = useAgentCards();
  const card = cards.data?.cards.find((item) => item.id === id);
  const threads = useThreads("inbox", null);
  const [thread, setThread] = useState(LATEST);
  const [tab, setTab] = useState(opening);
  const [tried, setTried] = useState<RunView | null>(null);
  const tryIt = useTryAgent();
  const router = useRouter();
  const mail = card?.id === "mail";
  // The page's own title on the full page; a heading inside the Agents chart.
  const Heading = onClose ? "h2" : "h1";
  if (cards.isPending) return <Skeleton className="h-6 w-full" />;
  if (!card) return <EmptyState icon="agent" title={t("agentPage.unknown")} />;
  const samples = (threads.data?.pages.flatMap((page) => page.threads) ?? []).slice(0, 20);
  const sample = thread === LATEST ? samples[0]?.id ?? null : Number(thread);
  const compact = Boolean(onClose);
  // Beside the chart each tab pads and scrolls itself under the one header row.
  const pane = (content: React.ReactNode, scroll = true) => (compact ? <div className={scroll ? "quiet-scroll min-h-0 flex-1 overflow-y-auto px-6 py-4" : "fill-column px-6 pt-3"}>{content}</div> : content);
  const tryButton = mail && sample !== null ? <Button loading={tryIt.isPending} onClick={() => tryIt.mutate(sample, { onSuccess: (view) => { setTried(view); setTab("runs"); } })}>{t("agentPage.tryIt")}</Button> : null;
  const tabs = [
    { value: "parts", label: t("agentPage.tab.prompt"), content: pane(<Parts compact={compact} action={compact ? tryButton : null} agent={id} thread={thread === LATEST ? null : Number(thread)} picker={<Select compact label={t("agentPage.sample")} value={thread} onChange={setThread} options={[{ value: LATEST, label: t("agentPage.sample.latest") }, ...samples.map((row) => ({ value: String(row.id), label: row.subject || t("mail.noSubject") }))]} />} />, false) },
    { value: "runs", label: t("agentPage.tab.runs"), content: pane(<Runs compact={compact} agent={id} tried={tried} />) },
    { value: "memory", label: t("agentPage.tab.memory"), content: pane(<TextLink href={`/agent/memory?agent=${encodeURIComponent(id)}`}>{t("agentPage.memory.open", { agent: card.name })}</TextLink>) },
    { value: "settings", label: t("agentPage.tab.settings"), content: pane(<div className="flex flex-col gap-6"><AgentDetail card={card} />{mail ? <><MailAgentCard /><MailLearning /></> : null}</div>) },
  ];
  const failed = tryIt.isError ? <ErrorState title={t("agentPage.tryFailed")} description={tryIt.error.message} /> : null;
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
        {failed}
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
        {tryButton}
      </header>
      {failed}
      <Tabs label={t("agentPage.tabs")} value={tab} onValueChange={setTab} tabs={tabs} />
    </div>
  );
}

// The model's rough count: about four characters to a token, shown short ("1.3k").
const short = new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 });
const tokensOf = (text: string) => (text ? short.format(Math.ceil(text.length / 4)) : "");

/** The Prompt tab (IL-2, IL-6): the whole prompt top to bottom, as the agent gets it, each part
 *  under its name and size. The list beside it jumps to a part; parts that are off fold away. */
// Beside the chart, Try it sits with the sample email it runs on.
function Parts({ agent, thread, picker, compact, action = null }: { agent: string; thread: number | null; picker: React.ReactNode; compact: boolean; action?: React.ReactNode }) {
  const preview = useAgentPreview(agent, thread);
  const [editing, setEditing] = useState<Editable | null>(null);
  const [hot, setHot] = useState<string | null>(null);
  const [view, setView] = useState<"preview" | "code">("preview");
  if (preview.isPending) return <Skeleton className="h-6 w-full" />;
  if (preview.isError || !preview.data) return <ErrorState title={t("agentPage.parts.error")} onRetry={() => void preview.refetch()} />;
  const data = preview.data;
  const parts = data.parts ?? [];
  const on = parts.filter((part) => part.on);
  const off = parts.filter((part) => !part.on);
  // Parts inside the task (starred, names you, …) travel with the email, so they share its section.
  const layered = on.filter((part) => !IN_TASK.has(part.name));
  const inTask = on.filter((part) => IN_TASK.has(part.name));
  const anchor = (name: string) => `prompt-${agent}-${name}`;
  // One level under the agent's name: h2 on its own page, h3 beside the chart.
  const PartHeading = compact ? "h3" : "h2";
  const jump = (name: string) => document.getElementById(anchor(name))?.scrollIntoView({ block: "start", behavior: "smooth" });
  const size = (part: AgentPart) => (part.edited ? t("agentPage.edited") : IN_TASK.has(part.name) ? t("agentPage.part.inEmail") : tokensOf(textOf(part, data)) || t("agentPage.part.none"));
  // Parts with something in them get a name in the list and a section; empty ones share one line.
  const filled = on.filter((part) => IN_TASK.has(part.name) || textOf(part, data) || part.edited);
  const empty = on.filter((part) => !filled.includes(part));
  const weight = (part: AgentPart) => (IN_TASK.has(part.name) ? 0 : textOf(part, data).length);
  const total = filled.reduce((sum, part) => sum + weight(part), 0) || 1;
  // Each part's share of the prompt, left to right, with a hair between them.
  const bars = filled.filter((part) => weight(part) > 0).reduce<{ part: AgentPart; x: number; w: number }[]>((out, part) => [...out, { part, x: out.reduce((sum, bar) => sum + bar.w, 0), w: weight(part) }], []);
  const pick = (part: AgentPart) => {
    if (part.editable && !compact) setEditing(part.name as Editable);
    jump(IN_TASK.has(part.name) ? "given" : part.name);
  };
  const section = (key: string, title: string, text: string, part?: AgentPart) => (
    <section key={key} id={anchor(key)} data-testid="prompt-part" className="flex scroll-mt-2 flex-col gap-1 border-b border-line-subtle py-4 last:border-b-0">
      <PartHeading className="group flex items-center gap-2 text-sm font-medium text-ink-primary">
        <span>{title}</span>
        <span className="font-normal tabular-nums text-ink-muted">{tokensOf(text)}</span>
        {part?.editable && !compact ? <Button variant="quiet" className="py-0 opacity-0 transition-opacity duration-fast focus-visible:opacity-100 group-hover:opacity-100" onClick={() => setEditing(part.name as Editable)}>{t("agentPage.edit")}</Button> : null}
      </PartHeading>
      {editing === part?.name && part ? (
        <PartEditor key={`${agent}:${part.name}`} agent={agent} part={part.name as Editable} />
      ) : (
        view === "preview" ? <div className="max-w-prose"><Markdown text={text} /></div> : <pre className="max-w-prose whitespace-pre-wrap font-mono text-sm text-ink-secondary">{text}</pre>
      )}
    </section>
  );
  return (
    <div className="fill-column">
      <div className="flex flex-col gap-3 border-b border-line-subtle pb-3">
        <div className="flex items-center gap-4">
          <span className="shrink-0 text-md font-medium tabular-nums text-ink-primary">{t("agentPage.tokens", { count: data.approx_tokens })}</span>
          <svg aria-hidden viewBox={`0 0 ${total} 1`} preserveAspectRatio="none" className="h-2 min-w-0 flex-1 overflow-hidden rounded-full">
            {bars.map(({ part, x, w }) => <rect key={part.name} x={x} y={0} width={Math.max(w - total / 400, 0)} height={1} className={`transition-colors duration-fast ${hot === part.name ? "fill-ink-secondary" : "fill-line-strong"}`} />)}
          </svg>
          <Segmented label={t("agentPage.view")} hideLabel value={view} onChange={setView} options={[{ value: "preview", label: t("agentPage.view.preview") }, { value: "code", label: t("agentPage.view.code") }]} />
          <div className="w-field shrink-0">{picker}</div>
          {action}
        </div>
        <ul aria-label={t("agentPage.parts.on")} className="flex flex-wrap items-center gap-x-1 gap-y-1">
          {filled.map((part) => (
            <li key={part.name}>
              <Pressable data-testid="agent-part" onClick={() => pick(part)} onMouseEnter={() => setHot(part.name)} onMouseLeave={() => setHot(null)} onFocus={() => setHot(part.name)} onBlur={() => setHot(null)} className="flex items-center gap-1 whitespace-nowrap rounded-md px-2 py-1 text-md text-ink-primary hover:bg-hover">
                <span>{partName(part.name)}</span>
                <span className="text-sm tabular-nums text-ink-muted">{size(part)}</span>
              </Pressable>
            </li>
          ))}
          {empty.length ? <li className="px-2 text-sm text-ink-muted">{t("agentPage.parts.emptyList", { names: empty.map((part) => partName(part.name)).join(", ") })}</li> : null}
          {off.length ? (
            <li>
              <details className="group">
                <summary className="focus-ring cursor-pointer rounded-md px-2 py-1 text-sm text-ink-muted hover:bg-hover">{tn("agentPage.parts.offCount", off.length)}</summary>
                <ul aria-label={t("agentPage.parts.off")} className="flex flex-wrap gap-x-3 px-2 text-sm text-ink-muted">{off.map((part) => <li key={part.name}>{partName(part.name)}</li>)}</ul>
              </details>
            </li>
          ) : null}
        </ul>
      </div>
      <div data-testid="agent-prompt" className="quiet-scroll min-h-0 flex-1 overflow-y-auto">
        {layered.filter((part) => filled.includes(part)).map((part) => section(part.name, partName(part.name), textOf(part, data), part))}
        {data.given || inTask.length ? section("given", t("agentPage.part.given"), data.given) : null}
        <p className="mb-5 pb-7 pt-4 text-sm text-ink-muted">{t("agentPage.parts.note")}</p>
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

function Runs({ agent, tried, compact }: { agent: string; tried: RunView | null; compact: boolean }) {
  const runs = useRuns(agent);
  const format = useDateTime();
  const [open, setOpen] = useState<number | null>(null);
  const turn = open ?? (tried ? null : Number(runs.data?.runs[0]?.id.replace("run-", "") ?? NaN) || null);
  const view = useRunView(tried && open === null ? null : turn);
  if (runs.isPending) return <Skeleton className="h-6 w-full" />;
  if (runs.isError) return <ErrorState title={t("agentPage.runs.error")} onRetry={() => void runs.refetch()} />;
  if (!runs.data.runs.length && !tried) return <EmptyState icon="activity" title={t("agentPage.runs.empty")} />;
  return (
    <div className={compact ? "flex flex-col gap-4" : "flex flex-wrap items-start gap-4"}>
      <ul aria-label={t("agentPage.tab.runs")} className={`flex flex-col ${compact ? "w-full" : "w-field"}`}>
        {tried ? (
          <li>
            <Pressable aria-pressed={open === null} onClick={() => setOpen(null)} className={`flex w-full flex-col rounded-md px-2 py-1 text-left hover:bg-hover ${open === null ? "bg-selected" : ""}`}>
              <span className="text-md text-ink-primary">{t("agentPage.tried")}</span>
              <span className="text-sm text-ink-muted">{tried.decided}</span>
            </Pressable>
          </li>
        ) : null}
        {runs.data.runs.map((run) => {
          const id = Number(run.id.replace("run-", ""));
          return (
            <li key={run.id}>
              <Pressable aria-pressed={turn === id && !(tried && open === null)} data-testid="agent-run" onClick={() => setOpen(id)} className={`flex w-full flex-col rounded-md px-2 py-1 text-left hover:bg-hover ${turn === id && !(tried && open === null) ? "bg-selected" : ""}`}>
                <span className="truncate text-md text-ink-primary">{run.name.replace(/^[^:]*:\s*/, "") || t("agentPage.run.untitled")}</span>
                <span className="text-sm tabular-nums text-ink-muted">{format(run.time)}</span>
              </Pressable>
            </li>
          );
        })}
      </ul>
      <div className="min-w-0 flex-1">
        {tried && open === null ? <RunDetail view={tried} /> : view.isPending ? <Skeleton className="h-6 w-full" /> : view.isError ? <ErrorState title={t("agentPage.runs.error")} onRetry={() => void view.refetch()} /> : view.data ? <RunDetail view={view.data} /> : null}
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

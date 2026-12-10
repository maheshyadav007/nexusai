"use client";

import { newId } from "@/ui/client/browser";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ApiRequestError } from "@/ui/client/api";
import type { Importance, Draft, MessageView } from "@/ui/client/contracts.generated";
import { useDateTime } from "@/ui/client/format";
import type { GenerationPhase } from "@/ui/client/generation";
import { useCategories, useFileSender, useForwardDraft, useMoveThread, useReplyDraft, useSetCategory, useSetImportance, useSetFlag, useSetRead, useSetStatus, useThread, type ThreadStatus } from "@/ui/client/mail";
import { useDraftReply, useSummarize, useThreadRuns, useThreadSummary, useRecordInteraction } from "@/ui/client/work";
import { AskAgent } from "@/ui/features/agent/AskAgent";
import { Icon } from "@/ui/icons";
import { Avatar } from "@/ui/primitives/Avatar";
import { Button } from "@/ui/primitives/Button";
import { GenerationSurface } from "@/ui/primitives/GenerationSurface";
import { Dialog } from "@/ui/primitives/Dialog";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Pressable } from "@/ui/primitives/Pressable";
import { Select } from "@/ui/primitives/Select";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { TextLink } from "@/ui/primitives/TextLink";
import { useToast } from "@/ui/primitives/Toast";
import { t, tn } from "@/ui/strings";
import { typing } from "@/ui/features/assistant/Shortcuts";
import { Menu } from "@/ui/primitives/Menu";
import { Tooltip } from "@/ui/primitives/Tooltip";
import type { ThreadRow } from "@/ui/client/contracts.generated";
import { AttachmentViewer, type OpenFile } from "./AttachmentViewer";
import { Composer } from "./Composer";
import { useNeighbours, useStep } from "./listOrder";
import { useThreadActions } from "./threadActions";
import { SafeMailFrame } from "./SafeMailFrame";
import { ThreadFiling } from "./ThreadFiling";

const STATUSES = [
  { value: "none", label: t("mail.status.none") },
  { value: "waiting_on_you", label: t("mail.status.waitingOnYou") },
  { value: "waiting_on_others", label: t("mail.status.waitingOnOthers") },
  { value: "resolved", label: t("mail.status.resolved") },
  { value: "fyi", label: t("mail.status.fyi") },
];

const IMPORTANCE = [
  { value: "high", label: t("mail.importance.high") },
  { value: "normal", label: t("mail.importance.normal") },
  { value: "low", label: t("mail.importance.low") },
];

// Past this it's a broadcast, and the names are left out rather than filling the screen.
const MOST_NAMED_RECIPIENTS = 10;
const toLine = (people: readonly string[]) =>
  people.length > MOST_NAMED_RECIPIENTS
    ? t("mail.toMany", { people: people.slice(0, MOST_NAMED_RECIPIENTS).join(", "), more: (people.length - MOST_NAMED_RECIPIENTS).toLocaleString() })
    : t("mail.toLine", { people: people.join(", ") });

const sizeOf = (bytes: number) => new Intl.NumberFormat(undefined, { style: "unit", unit: bytes < 1024 ** 2 ? "kilobyte" : "megabyte", maximumFractionDigits: 1 }).format(bytes < 1024 ** 2 ? bytes / 1024 : bytes / 1024 ** 2);

// Pictures sent as attachments are shown small under the mail, the way Outlook does.
const PICTURE = /\.(png|jpe?g|gif|webp)$/i;

/** The files of a message that can be read: not the risky ones, and not the hidden signature pictures. */
export const readable = (message: MessageView): OpenFile[] => message.attachments.filter((item) => item.kind !== "risky" && item.kind !== "signature").map((item) => ({ message: message.id, index: item.index, name: item.filename }));

function Attachments({ message, onOpen }: { message: MessageView; onOpen: (index: number) => void }) {
  const [showHidden, setShowHidden] = useState(false);
  const shown = message.attachments.filter((item) => showHidden || item.kind !== "signature");
  const pictures = shown.filter((item) => item.kind === "attachment" && PICTURE.test(item.filename));
  return (
    <div className="flex flex-col items-start gap-2">
      {pictures.length > 0 ? (
        <ul aria-label={t("mail.imageAttachments")} className="flex flex-wrap gap-2">
          {pictures.map((item) => {
            const address = `/api/documents/file?key=${encodeURIComponent(`m:${message.id}:${item.index}`)}&inline=true`;
            return (
              <li key={item.index}>
                <a href={address} target="_blank" rel="noreferrer" className="focus-ring block overflow-hidden rounded-md border border-line-subtle">
                  <img src={address} alt={item.filename} data-testid="picture-attachment" loading="lazy" className="block h-thumb w-auto max-w-thumb-wide object-cover" onError={(event) => { event.currentTarget.closest("li")?.setAttribute("hidden", ""); }} />
                </a>
              </li>
            );
          })}
        </ul>
      ) : null}
      {shown.length > 0 ? (
        <ul className="flex flex-wrap gap-2">
          {shown.map((item) => (
            <li key={item.index} className="flex items-center gap-2 rounded-md border border-line-subtle px-3 py-1 text-sm text-ink-secondary">
              <Icon name="attachment" className="h-3 w-3" />
              {item.kind === "risky" ? (
                <span className="text-status-danger">{t("mail.risky", { name: item.filename })}</span>
              ) : (
                // A click reads it here; the link still saves it, from its menu or a middle click.
                <a className="focus-ring rounded-sm underline underline-offset-2" href={`/api/mail/attachment/${message.id}/${item.index}`} onClick={(event) => { if (event.metaKey || event.ctrlKey || event.shiftKey) return; event.preventDefault(); onOpen(item.index); }}>
                  {item.filename}
                </a>
              )}
              <span className="tabular-nums text-ink-muted">{sizeOf(item.size)}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {message.hidden_attachments > 0 ? (
        <Button variant="quiet" className="py-px" onClick={() => setShowHidden((current) => !current)}>
          {t(showHidden ? "mail.hidden.hide" : "mail.hidden.show", { count: message.hidden_attachments })}
        </Button>
      ) : null}
    </div>
  );
}

function Body({ message }: { message: MessageView }) {
  const [showAll, setShowAll] = useState(false);
  if (message.encrypted) return <p className="rounded-md bg-surface-sunken p-3 text-md text-ink-secondary">{t(message.encrypted === "smime" ? "mail.encrypted.smime" : "mail.encrypted.pgp")}</p>;
  if (message.html) return <SafeMailFrame html={message.html} title={message.subject || t("mail.noSubject")} showImages={message.show_images ?? true} sender={message.from_addr} />;
  const hasQuoted = message.text.trim() !== message.own_text.trim();
  return (
    <div className="flex flex-col items-start gap-2">
      <div className="whitespace-pre-wrap break-words text-md text-ink-primary">{showAll ? message.text : message.own_text || message.text}</div>
      {hasQuoted ? (
        <Button variant="quiet" className="py-px" onClick={() => setShowAll((current) => !current)}>
          {t(showAll ? "mail.quotes.hide" : "mail.quotes.show")}
        </Button>
      ) : null}
    </div>
  );
}

const DRAFT_PARAM = "draft";

function SummaryAction({ id, pending, run }: { id: number; pending: boolean; run: () => void }) {
  const summary = useThreadSummary(id);
  const data = summary.data;
  if (data?.text && !data.new_messages) return null;
  return (
    <Button variant="ai" loading={pending} onClick={run}>
      {t(data?.text ? "summary.update" : "summary.summarize")}
    </Button>
  );
}

function SummaryBlock({ id, pending, phase, error, retry }: { id: number; pending: boolean; phase: GenerationPhase; error: string | null; retry: () => void }) {
  const summary = useThreadSummary(id);
  const data = summary.data;
  if (!data?.text && !pending && !error) return null;
  return (
    <section aria-label={t("summary.title")} className="flex flex-col gap-2">
      {pending ? <GenerationSurface phase={phase} label={t("generation.summary")} placeholder={!data?.text} /> : null}
      {data?.text ? <fieldset data-testid="summary-result" className="ai-result min-w-0 rounded-md px-4 pb-3">
        <legend className="px-2 text-sm font-medium text-ink-secondary">{t("summary.title")}</legend>
        <p data-testid="summary-text" className="whitespace-pre-wrap text-md text-ink-primary">{data.text}</p>
      </fieldset> : null}
      {error ? <ErrorState title={t("generation.summaryFailed")} description={error} onRetry={retry} /> : null}
      {data?.text && data.changed ? <p className="text-sm text-ink-secondary">{t("summary.changed")}</p> : null}
      {data?.text && data.partial ? <p className="text-sm text-ink-secondary">{t("summary.partial")}</p> : null}
      {data?.text && data.new_messages && !data.changed ? <p className="text-sm text-ink-secondary">{tn("summary.new", data.new_messages)}</p> : null}
    </section>
  );
}

function WhyHere({ thread, reason }: { thread: number; reason: string }) {
  const [open, setOpen] = useState(false);
  const runs = useThreadRuns(thread, open);
  const format = useDateTime();
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm text-ink-muted">
      <span>{t("mail.why", { reason })}</span>
      <Dialog title={t("runs.title")} shape="drawer" open={open} onOpenChange={setOpen} trigger={<Button variant="quiet" className="py-px">{t("runs.open")}</Button>}>
        <ul className="flex flex-col gap-3 overflow-y-auto">
          {(runs.data?.runs ?? []).map((run) => (
            <li key={run.id} data-testid="triage-run" className="flex flex-col gap-1 rounded-md border border-line-subtle p-3 text-md text-ink-secondary">
              <span className="text-sm tabular-nums text-ink-muted">{format(run.time)}</span>
              {run.summary ? <p className="text-ink-primary">{run.summary}</p> : null}
              {run.reason ? <p>{run.reason}</p> : null}
              {run.error ? <p className="text-status-danger">{run.error}</p> : null}
              {(run.facts ?? []).map((fact) => <p key={fact} className="text-sm">{fact}</p>)}
              {run.suggested_action ? <p className="text-sm">{t("runs.action", { action: run.suggested_action })}</p> : null}
            </li>
          ))}
          {runs.isSuccess && !runs.data.runs.length ? <li className="text-md text-ink-muted">{t("runs.none")}</li> : null}
        </ul>
      </Dialog>
    </div>
  );
}

function MessageCard({ message, open: startsOpen, cited = false, onReply, onForward, onOpenFile, threadWhy }: { message: MessageView; open: boolean; cited?: boolean; onReply: (message: MessageView, replyAll: boolean) => void; onForward: (message: MessageView) => void; onOpenFile: (index: number) => void; threadWhy: string | null | undefined }) {
  const [open, setOpen] = useState(startsOpen || cited);
  const format = useDateTime();
  const sender = message.from_name || message.from_addr;
  // The message a citation points to is open, in view and marked, so it's clear what was meant.
  const scrolled = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (cited) scrolled.current?.scrollIntoView({ block: "start" });
  }, [cited]);
  return (
    <article ref={scrolled} data-testid="message" data-cited={cited || undefined} className={`border-b border-line-subtle last:border-b-0 ${cited ? "rounded-md bg-surface-sunken px-2" : ""}`}>
      <Pressable aria-expanded={open} onClick={() => setOpen((current) => !current)} className="focus-ring flex w-full items-center gap-2 rounded-md py-3 text-left">
        <Avatar name={sender} />
        <span className="flex min-w-0 flex-1 flex-col">
          {/* The name, and its address on pointing at it. */}
          <Tooltip content={message.from_addr}>
            <span className={`self-start truncate text-md ${message.read ? "text-ink-primary" : "font-medium text-ink-primary"}`}>{sender}</span>
          </Tooltip>
          {open ? (
            <span className="truncate text-sm text-ink-muted">
              {toLine([...message.to, ...message.cc])}
              {message.signed ? ` · ${t("mail.signed")}` : ""}
            </span>
          ) : (
            <span className="truncate text-sm text-ink-muted">{message.own_text.slice(0, 120)}</span>
          )}
        </span>
        <span className="shrink-0 text-sm tabular-nums text-ink-muted">{format(message.date)}</span>
      </Pressable>
      {open ? (
        <div className="flex flex-col gap-3 pb-4 pl-6">
          {message.added.length > 0 ? <p className="text-sm text-ink-secondary">{t("mail.people.added", { people: message.added.join(", ") })}</p> : null}
          {message.dropped.length > 0 ? <p className="text-sm text-ink-secondary">{t("mail.people.dropped", { people: message.dropped.join(", ") })}</p> : null}
          {message.why && message.why !== threadWhy ? <p className="text-sm text-ink-muted">{t("mail.why", { reason: message.why })}</p> : null}
          <Body message={message} />
          <Attachments message={message} onOpen={onOpenFile} />
          <div className="flex flex-wrap gap-1">
            <Button onClick={() => onReply(message, false)}>
              <Icon name="reply" />
              {t("mail.reply")}
            </Button>
            <Button variant="quiet" onClick={() => onReply(message, true)}>
              <Icon name="replyAll" />
              {t("mail.replyAll")}
            </Button>
            <Button variant="quiet" onClick={() => onForward(message)}>
              <Icon name="forward" />
              {t("mail.forward")}
            </Button>
          </div>
        </div>
      ) : null}
    </article>
  );
}

const NO_CATEGORY = "none";

/** Move to a folder, from the header. */
function MoveMenu({ row }: { row: ThreadRow }) {
  const categories = useCategories();
  const setCategory = useSetCategory();
  const items = (categories.data?.categories ?? []).filter((item) => !item.proposed && item.name !== row.category).map((item) => ({ id: item.name, label: item.name, onSelect: () => setCategory.mutate({ id: row.id, category: item.name }) }));
  return <Menu label={t("mail.moveTo")} items={items} trigger={<IconButton icon="folder" label={t("mail.moveTo")} />} />;
}

/** The rare actions: always file this sender here, keep it from the AI, ask about it. */
function MoreMenu({ row, sender, name }: { row: ThreadRow; sender: string; name: string }) {
  const categories = useCategories();
  const fileSender = useFileSender();
  const toast = useToast();
  const actions = useThreadActions(row);
  const always = (folder: string) => fileSender.mutate({ sender, folder }, {
    onSuccess: () => toast({ title: t("mail.always.done", { sender: name, folder }) }),
    onError: (error) => toast({ title: error.message, tone: "danger" }),
  });
  const folders = (categories.data?.categories ?? []).filter((item) => !item.proposed);
  const items = [
    ...(sender ? [row.category
      ? { id: "always", label: t("mail.always", { sender: name, folder: row.category }), icon: "folderRule" as const, onSelect: () => always(row.category as string) }
      : { id: "always", label: t("mail.always", { sender: name, folder: "…" }), icon: "folderRule" as const, items: folders.map((item) => ({ id: `always-${item.name}`, label: item.name, onSelect: () => always(item.name) })) }] : []),
    ...actions.filter((item) => ["hide", "inbox", "not-about-me", "ask"].includes(item.id)),
  ];
  return <Menu label={t("mail.moreActions")} items={items} trigger={<IconButton icon="more" label={t("mail.moreActions")} />} />;
}

/** Up and down to the conversations around this one in the list, also with k and j. */
function Neighbours({ id }: { id: number }) {
  const router = useRouter();
  const { previous, next } = useNeighbours(id);
  const step = useStep();
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey || typing(event.target)) return;
      if (document.querySelector("[role=dialog], [role=menu]")) return;
      if (event.key !== "k" && event.key !== "j") return;
      const to = step(event.key === "k" ? -1 : 1);
      event.preventDefault();
      if (to) router.push(to);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [step, router]);
  return (
    <>
      <IconButton icon="moveUp" label={t("mail.previous")} disabled={!previous} onClick={() => previous && router.push(previous)} />
      <IconButton icon="moveDown" label={t("mail.next")} disabled={!next} onClick={() => next && router.push(next)} />
    </>
  );
}

export function ThreadScreen({ id, onLeave, folder: backTo, cited }: { id: number; onLeave?: () => void; folder?: string; cited?: number | null }) {
  const toast = useToast();
  const router = useRouter();
  const pathname = usePathname();
  const folder = backTo ?? pathname.slice(0, pathname.lastIndexOf("/"));
  const thread = useThread(id);
  const recordInteraction = useRecordInteraction();
  const observed = useRef<number | null>(null);
  useEffect(() => {
    if (thread.isSuccess && observed.current !== id) {
      observed.current = id;
      recordInteraction.mutate({id: newId(), thread: id, action: "opened"});
    }
  }, [id, thread.isSuccess, recordInteraction]);
  const setRead = useSetRead();
  const setFlag = useSetFlag();
  const move = useMoveThread();
  const setStatus = useSetStatus();
  const setCategory = useSetCategory();
  const setImportance = useSetImportance();
  const categories = useCategories();
  const replyDraft = useReplyDraft();
  const forwardDraft = useForwardDraft();
  const writeReply = useDraftReply();
  const summarize = useSummarize();
  const [composing, setComposing] = useState<{ draft: Draft; dropped: string[] } | null>(null);
  const [viewing, setViewing] = useState<{ files: OpenFile[]; at: number } | null>(null);
  const composer = useRef<HTMLElement>(null);
  const opened = composing !== null || replyDraft.isPending;
  useEffect(() => {
    if (opened) composer.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [opened]);
  // Today can send someone here to draft a reply straight away.
  const asked = useRef(false);
  const latest = thread.data?.messages.at(-1);
  const drafting = writeReply.isPending || replyDraft.isPending;
  const [draftRequested, setDraftRequested] = useState(false);
  const [generated, setGenerated] = useState<{ body: string; id: number | null } | null>(null);
  const draftReply = () => {
    if (!latest || drafting) return;
    setDraftRequested(true);
    setGenerated(null);
    writeReply.reset();
    replyDraft.mutate({ message_id: latest.id, reply_all: false }, {
      onSuccess: (result) => {
        setComposing({ draft: result.draft, dropped: result.dropped });
        writeReply.mutate(id, {
          onSuccess: ({ body, draft_id }) => setGenerated({ body: result.draft.body ? `${body}\n\n${result.draft.body}` : body, id: draft_id ?? null }),
        });
      },
    });
  };
  useEffect(() => {
    if (asked.current || !latest || new URLSearchParams(window.location.search).get(DRAFT_PARAM) === null) return;
    asked.current = true;
    router.replace(window.location.pathname);
    draftReply();
  }, [latest]);

  const unread = thread.data?.thread.unread_count ?? 0;
  const { mutate: markRead } = setRead;
  useEffect(() => {
    if (unread > 0) markRead({ id, read: true });
    // Once on opening: marking unread on purpose mustn't be undone straight away.
  }, [id, thread.isSuccess]);

  if (thread.isPending) return <div aria-busy className="mx-auto flex max-w-reading flex-col gap-3 p-6"><Skeleton className="h-6 w-1/2" /><Skeleton /></div>;
  if (thread.isError) {
    if (thread.error instanceof ApiRequestError && thread.error.detail.code === "thread.not_found") {
      return (
        <div className="mx-auto max-w-reading p-6">
          {move.error ? <ErrorState title={move.error.message} /> : null}
        <h2 className="mb-4 text-xl font-medium text-ink-primary">{t("mail.gone.title")}</h2>
          <EmptyState icon="inbox" title={t("mail.gone.description")} action={<TextLink href={folder}>{t("mail.backToInbox")}</TextLink>} />
        </div>
      );
    }
    return <div className="mx-auto max-w-reading p-6"><ErrorState title={t("mail.thread.error")} onRetry={() => void thread.refetch()} /></div>;
  }
  const { thread: row, messages } = thread.data;
  const forward = (message: MessageView) => forwardDraft.mutate({ message_id: message.id }, { onSuccess: (result) => setComposing({ draft: result.draft, dropped: [] }), onError: (error) => toast({ title: t("mail.forwardFailed"), description: error.message, tone: "danger" }) });
  const reply = (message: MessageView, replyAll: boolean) => replyDraft.mutate({ message_id: message.id, reply_all: replyAll }, { onSuccess: (result) => setComposing({ draft: result.draft, dropped: result.dropped }) });
  const names = (categories.data?.categories ?? []).filter((item) => !item.proposed).map((item) => item.name);
  const categoryOptions = [{ value: NO_CATEGORY, label: t("mail.category.none") }, ...[...new Set([...names, ...(row.category ? [row.category] : [])])].map((name) => ({ value: name, label: name }))];
  const moveAway = (to: "archive" | "trash") => move.mutate({ id, to }, { onSuccess: () => {
    toast({ title: t(to === "archive" ? "mail.moved.archive" : "mail.moved.trash"), action: { label: t("mail.undo"), run: () => move.mutate({ id, to: "inbox" }, { onError: (error) => toast({ title: error.message, tone: "danger" }) }) } });
    if (onLeave) onLeave(); else router.push(folder);
  } });
  const canRestore = messages.some((message) => message.folder === "archive" || message.folder === "trash") && !messages.some((message) => message.folder === "inbox");
  return (
    <div data-reading className="mx-auto flex max-w-reading animate-fade flex-col gap-4 p-6">
      <header className="group/meta flex flex-col gap-3">
        <div className="flex items-center gap-1">
          <TextLink href={folder} className="text-sm md:hidden">{t("mail.backToInbox")}</TextLink>
          <Neighbours id={id} />
          <AskAgent context={[`thread:${id}`]} title={row.subject || t("mail.noSubject")} />
          <SummaryAction id={id} pending={summarize.isPending} run={() => summarize.mutate(id)} />
          <Button variant="ai" thinking data-testid="draft-reply" loading={drafting} disabled={composing !== null} onClick={draftReply}>{t(drafting ? "mail.draftReply.working" : "mail.draftReply")}</Button>
          <span className="flex-1" />
          <IconButton icon="starred" label={t(row.flagged ? "mail.unflag" : "mail.flag")} onClick={() => setFlag.mutate({ id, flagged: !row.flagged })} />
          <IconButton icon="markUnread" label={t("mail.markUnread")} onClick={() => setRead.mutate({ id, read: false })} />
          <MoveMenu row={row} />
          {canRestore ? <Button disabled={move.isPending} onClick={() => move.mutate({ id, to: "inbox" })}>{t("mail.restore")}</Button> : null}
          <IconButton icon="archive" label={t("mail.archive")} disabled={move.isPending} onClick={() => moveAway("archive")} />
          <IconButton icon="trash" label={t("mail.delete")} disabled={move.isPending} onClick={() => moveAway("trash")} />
          <MoreMenu row={row} sender={messages[0]?.from_addr ?? ""} name={messages[0]?.from_name || messages[0]?.from_addr || ""} />
        </div>
        <h2 className="break-words text-xl font-medium text-ink-primary">{row.subject || t("mail.noSubject")}</h2>
        {/* Status, importance and folder wait for the pointer, like a row's meta in the list. */}
        {/* Faded, not hidden: still there for a screen reader and the Tab key. */}
        <div className="flex flex-wrap items-center gap-2 opacity-0 transition-opacity duration-fast focus-within:opacity-100 group-hover/meta:opacity-100">
          <Select quiet label={t("mail.status.label")} value={row.status} options={STATUSES} onChange={(status) => setStatus.mutate({ id, status: status as ThreadStatus })} />
          <Select quiet label={t("mail.importance.label")} value={row.importance} options={IMPORTANCE} onChange={(importance) => setImportance.mutate({ id, importance: importance as Importance })} />
          <Select quiet label={t("mail.category")} value={row.category ?? NO_CATEGORY} options={categoryOptions} onChange={(category) => setCategory.mutate({ id, category: category === NO_CATEGORY ? null : category })} />
        </div>
        <ThreadFiling thread={row} messages={messages} />
        {row.why ? <WhyHere thread={id} reason={row.why} /> : null}
        <SummaryBlock id={id} pending={summarize.isPending} phase={summarize.phase} error={summarize.error?.message ?? null} retry={() => summarize.mutate(id)} />
      </header>
      <div className="flex flex-col">
        {messages.map((message, index) => (
          <MessageCard threadWhy={row.why} key={message.id} message={message} open={index === messages.length - 1} cited={message.id === cited} onReply={reply} onForward={forward} onOpenFile={(file) => { const files = readable(message); setViewing({ files, at: Math.max(0, files.findIndex((item) => item.index === file)) }); }} />
        ))}
      </div>
      {viewing ? <AttachmentViewer files={viewing.files} at={viewing.at} onAt={(at) => setViewing({ ...viewing, at })} onClose={() => setViewing(null)} /> : null}
      {draftRequested && !composing ? <section ref={composer} className="rounded-lg bg-surface-sunken p-4">{replyDraft.isPending ? <GenerationSurface phase="preparing" label={t("generation.reply")} placeholder /> : null}{replyDraft.error ? <ErrorState title={t("generation.replyFailed")} description={replyDraft.error.message} onRetry={draftReply} /> : null}</section> : null}
      {composing ? (
        <section ref={composer} className="rounded-lg bg-surface-sunken p-4">
          <Composer key={`${composing.draft.reply_to_message_id ?? "new"}-${composing.draft.subject}`} initial={composing.draft} dropped={composing.dropped} generation={writeReply.isPending ? writeReply.phase : undefined} generated={generated} generationFailed={draftRequested && writeReply.isError} onDone={() => { setComposing(null); setDraftRequested(false); setGenerated(null); }} />
          {draftRequested && writeReply.error ? <ErrorState title={t("generation.replyFailed")} description={writeReply.error.message} onRetry={draftReply} /> : null}
        </section>
      ) : null}
    </div>
  );
}

"use client";

import { type DragEvent, useEffect, useRef, useState } from "react";
import type { GenerationPhase } from "@/ui/client/generation";
import { ApiRequestError } from "@/ui/client/api";
import type { Draft, DraftAttachment, Recipient } from "@/ui/client/contracts.generated";
import { query } from "@/ui/client/api";
import { useAttachFile, useRemoveDraft, useSaveDraft, useSendMail } from "@/ui/client/mail";
import { useLeadName } from "@/ui/client/home";
import { useRewrite } from "@/ui/client/work";
import { useProfile } from "@/ui/client/onboarding";
import type { SendProblem } from "@/ui/client/contracts.generated";
import { sizeOf } from "@/ui/features/documents/sizes";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { IconButton } from "@/ui/primitives/IconButton";
import { Menu } from "@/ui/primitives/Menu";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Field } from "@/ui/primitives/Field";
import { GenerationSurface } from "@/ui/primitives/GenerationSurface";
import { Input, Textarea } from "@/ui/primitives/Input";
import { BareInput } from "@/ui/primitives/Pressable";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import { RecipientField } from "./RecipientField";

const ADDRESS = /^[^@\s<>]+@[^@\s<>]+$/;

const format = (people: readonly Recipient[] | undefined) => (people ?? []).map((person) => person.address).join(", ");

function parse(text: string): { people: Recipient[]; bad: string[] } {
  const parts = text.split(/[,;\s]+/).filter(Boolean);
  return { people: parts.filter((part) => ADDRESS.test(part)).map((address) => ({ address })), bad: parts.filter((part) => !ADDRESS.test(part)) };
}

// The usual line above a signature, so mail programs can tell it from the message.
const SIGNATURE_LINE = "-- ";
const FORWARDED = "\n\n---------- Forwarded message";
// The message replied to, as the reply draft brings it: "On …, … wrote:" and > lines, at the end.
const QUOTED = /\n\nOn [^\n]+ wrote:\n(?:>[^\n]*(?:\n|$))*$/;
const AUTOSAVE_MS = 1500;

/** What they write, and the quoted message under it, which stays folded and as it was. */
export function splitQuote(body: string): [string, string] {
  const found = QUOTED.exec(body);
  return found ? [body.slice(0, found.index), found[0]] : [body, ""];
}

/** Their words and what follows them (the signature), so Posty rewrites only the words. */
const splitSignature = (text: string): [string, string] => {
  const at = text.indexOf(`\n\n${SIGNATURE_LINE}\n`);
  return at < 0 ? [text, ""] : [text.slice(0, at), text.slice(at)];
};

/** Whether a saved draft says something yet, besides the signature and the quoted message. */
export const hasWords = (draft: Draft) => draft.id != null && Boolean(splitSignature(splitQuote(draft.body ?? "")[0])[0].trim());

/** Their signature under what they write, once. In a forward it sits above the forwarded mail. */
export function signed(body: string, signature: string): string {
  if (!signature || body.includes(signature)) return body;
  const block = `${SIGNATURE_LINE}\n${signature}`;
  if (body.startsWith(FORWARDED)) return `\n\n${block}${body}`;
  return body.trim() ? `${body.trimEnd()}\n\n${block}` : `\n\n${block}`;
}

const messageOf = (error: unknown) => (error instanceof ApiRequestError ? error.detail.message : t("settings.models.error"));

export function Composer({ initial, dropped = [], onDone, generation, generated, generationFailed = false }: { initial: Draft; dropped?: readonly string[]; onDone: () => void; generation?: GenerationPhase | undefined; generated?: { body: string; id: number | null } | null; generationFailed?: boolean }) {
  const toast = useToast();
  const [to, setTo] = useState(format(initial.to));
  const [cc, setCc] = useState(format(initial.cc));
  const [bcc, setBcc] = useState(format(initial.bcc));
  const [subject, setSubject] = useState(initial.subject ?? "");
  const [own, quote] = splitQuote(initial.body ?? "");
  const [body, setBody] = useState(own);
  const [showQuote, setShowQuote] = useState(false);
  const [files, setFiles] = useState<DraftAttachment[]>(initial.attachments ?? []);
  const attach = useAttachFile();
  const picker = useRef<HTMLInputElement>(null);
  const profile = useProfile();
  const signature = profile.data?.signature?.trim() ?? "";
  const signedOnce = useRef(false);
  // A new mail, reply or forward starts with the signature. A saved draft already has its own.
  useEffect(() => {
    if (signedOnce.current || initial.id || !profile.data) return;
    signedOnce.current = true;
    setBody((current) => signed(current, signature));
  }, [initial.id, profile.data, signature]);
  const save = useSaveDraft();
  const send = useSendMail();
  const remove = useRemoveDraft();
  const [id, setId] = useState(initial.id ?? null);
  const idNow = useRef(id);
  idNow.current = id;
  useEffect(() => {
    if (!generated) return;
    setBody(signed(generated.body, signature));
    if (generated.id !== null) setId(generated.id);
    // The signature is read when the reply arrives, not again each time it changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [generated]);
  const generating = generation !== undefined;
  const [problems, setProblems] = useState<SendProblem[]>([]);
  const [countdown, setCountdown] = useState<number | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const opened = useRef(new Date().toISOString());

  const parsed = { to: parse(to), cc: parse(cc), bcc: parse(bcc) };
  const bad = [...parsed.to.bad, ...parsed.cc.bad, ...parsed.bcc.bad];
  const noRecipients = parsed.to.people.length + parsed.cc.people.length + parsed.bcc.people.length === 0;
  const draft = (): Draft => ({ ...initial, id: idNow.current, to: parsed.to.people, cc: parsed.cc.people, bcc: parsed.bcc.people, subject, body: body + quote, attachments: files });

  // Saves itself a moment after they stop, so nothing written is lost. One save at a time, so the
  // first one's id is used by the next and there's never a second copy.
  const edited = useRef(false);
  const closed = useRef(false);
  const saving = useRef<Promise<unknown> | null>(null);
  const [savedAt, setSavedAt] = useState<Date | null>(null);
  const edit = <T,>(set: (value: T) => void) => (value: T) => {
    edited.current = true;
    set(value);
  };
  const persist = async () => {
    while (saving.current) await saving.current.catch(() => undefined);
    const run = save.mutateAsync(draft()).then((saved) => {
      idNow.current = saved.id ?? null;
      setId(saved.id ?? null);
      setSavedAt(new Date());
    });
    saving.current = run;
    try {
      await run;
    } finally {
      if (saving.current === run) saving.current = null;
    }
  };
  useEffect(() => {
    if (!edited.current || generating || countdown !== null) return;
    const timer = setTimeout(() => {
      if (!closed.current) void persist().catch(() => undefined);
    }, AUTOSAVE_MS);
    return () => clearTimeout(timer);
    // persist reads the fields through draft(); these are what changing means.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [to, cc, bcc, subject, body, files, generating, countdown]);

  const lead = useLeadName();
  const rewrite = useRewrite();
  const [words, signature_] = splitSignature(body);
  const [asking, setAsking] = useState(false);
  const [ask, setAsk] = useState("");
  const [offered, setOffered] = useState<string | null>(null);
  const pen = (how: "improve" | "shorter" | "friendlier" | "ask") =>
    rewrite.mutate({ text: words, how, ...(how === "ask" ? { ask } : {}) }, { onSuccess: (result) => { setOffered(result.text); setAsking(false); } });
  const [dragging, setDragging] = useState(false);
  const hasFiles = (event: DragEvent) => Array.from(event.dataTransfer?.types ?? []).includes("Files");
  const addFiles = async (picked: FileList | null) => {
    for (const file of Array.from(picked ?? [])) {
      try {
        const added = await attach.mutateAsync(file);
        edited.current = true;
        setFiles((current) => [...current, added]);
      } catch (error) {
        toast({ title: t("mail.attachFailed", { name: file.name }), description: messageOf(error), tone: "danger" });
      }
    }
    if (picker.current) picker.current.value = "";
  };

  const deliver = () =>
    send.mutate(draft(), {
      onSuccess: () => {
        closed.current = true;
        toast({ title: t("mail.sent") });
        onDone();
      },
      // Kept in Drafts, so a failed send loses nothing and can be tried again from there too.
      onError: () => void persist().catch(() => undefined),
    });
  const discard = async () => {
    closed.current = true;
    while (saving.current) await saving.current.catch(() => undefined);
    if (idNow.current) remove.mutate(idNow.current);
    onDone();
  };

  /** A short window to change your mind, because a sent mail can't be recalled. */
  const startUndoWindow = (seconds: number) => {
    if (seconds <= 0) {
      deliver();
      return;
    }
    let left = seconds;
    setCountdown(left);
    timer.current = setInterval(() => {
      left -= 1;
      setCountdown(left);
      if (left <= 0) {
        if (timer.current) clearInterval(timer.current);
        setCountdown(null);
        deliver();
      }
    }, 1000);
  };
  const cancelSend = () => {
    if (timer.current) clearInterval(timer.current);
    setCountdown(null);
  };
  const checkThenSend = async (confirmed: boolean) => {
    const result = await query("mail.checkSend", { draft: draft(), written_after: opened.current });
    const found = result.problems ?? [];
    if (found.length && !confirmed) {
      setProblems(found);
      return;
    }
    setProblems([]);
    startUndoWindow(result.undo_seconds ?? 0);
  };
  const blocked = problems.some((problem) => problem.level === "block");

  return (
    <form
      aria-label={t("mail.compose")}
      className="group/draft relative flex flex-col gap-3"
      onDragEnter={(event) => { if (hasFiles(event)) { event.preventDefault(); setDragging(true); } }}
      onDragOver={(event) => { if (hasFiles(event)) event.preventDefault(); }}
      onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false); }}
      onDrop={(event) => {
        if (!event.dataTransfer?.files.length) return;
        event.preventDefault();
        setDragging(false);
        void addFiles(event.dataTransfer.files);
      }}
      onSubmit={(event) => {
        event.preventDefault();
        void checkThenSend(false);
      }}
    >
      {dropped.length > 0 ? <p className="text-md text-status-warning">{t("mail.dropped", { people: dropped.join(", ") })}</p> : null}
      <Field label={t("mail.to")} {...(bad.length ? { error: t("mail.badAddress", { address: bad[0] ?? "" }) } : {})}>
        {({ invalid, ...control }) => <RecipientField invalid={invalid} value={to} onChange={edit(setTo)} {...control} />}
      </Field>
      <div className="grid gap-3 md:grid-cols-2">
        <Field label={t("mail.cc")}>{({ invalid, ...control }) => <RecipientField invalid={invalid} value={cc} onChange={edit(setCc)} {...control} />}</Field>
        <Field label={t("mail.bcc")}>{({ invalid, ...control }) => <RecipientField invalid={invalid} value={bcc} onChange={edit(setBcc)} {...control} />}</Field>
      </div>
      <Field label={t("mail.subject")}>{({ invalid, ...control }) => <Input invalid={invalid} value={subject} onChange={(event) => edit(setSubject)(event.target.value)} {...control} />}</Field>
      {generating ? <div className="flex flex-col gap-2"><p className="text-md text-ink-primary">{t("mail.body")}</p><GenerationSurface phase={generation} label={t("generation.reply")} placeholder /></div> : <Field label={t("mail.body")}>{({ invalid, ...control }) => <Textarea invalid={invalid} rows={8} value={body} onChange={(event) => edit(setBody)(event.target.value)} {...control} />}</Field>}
      {quote ? (
        <div className="flex flex-col items-start gap-2">
          <Button variant="quiet" aria-expanded={showQuote} onClick={() => setShowQuote((open) => !open)}>{quote.trim().split("\n")[0]}</Button>
          {showQuote ? <p data-testid="draft-quote" className="whitespace-pre-wrap border-l-2 border-line-subtle pl-3 text-md text-ink-secondary">{quote.trim().split("\n").slice(1).map((line) => line.replace(/^> ?/, "")).join("\n")}</p> : null}
        </div>
      ) : null}
      {asking ? (
        <div className="flex items-end gap-2">
          <Field label={t("mail.rewrite.askLabel", { agent: lead })}>{({ invalid, ...control }) => <Input invalid={invalid} value={ask} autoFocus onChange={(event) => setAsk(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); if (ask.trim()) pen("ask"); } }} {...control} />}</Field>
          <Button loading={rewrite.isPending} disabled={!ask.trim()} onClick={() => pen("ask")}>{t("mail.rewrite.go")}</Button>
          <Button variant="quiet" onClick={() => setAsking(false)}>{t("mail.rewrite.keep")}</Button>
        </div>
      ) : null}
      {offered !== null ? (
        <section aria-label={t("mail.rewrite.offered", { agent: lead })} className="flex flex-col gap-3 rounded-md bg-surface-sunken p-3">
          <p className="text-sm text-ink-muted">{t("mail.rewrite.offered", { agent: lead })}</p>
          <p className="whitespace-pre-wrap text-md text-ink-primary">{offered}</p>
          <div className="flex gap-2">
            <Button variant="primary" onClick={() => { edit(setBody)(offered + signature_); setOffered(null); }}>{t("mail.rewrite.use")}</Button>
            <Button variant="quiet" onClick={() => setOffered(null)}>{t("mail.rewrite.keep")}</Button>
          </div>
        </section>
      ) : null}
      {rewrite.isError ? <ErrorState title={t("mail.rewrite.failed")} description={messageOf(rewrite.error)} /> : null}
      {files.length ? (
        <ul aria-label={t("mail.attachments")} className="flex flex-wrap gap-2">
          {files.map((file, index) => (
            <li key={`${file.upload ?? file.key ?? file.name}-${index}`} data-testid="draft-attachment" className="flex min-w-0 items-center gap-2 rounded-md border border-line-subtle py-px pl-3 pr-1 text-sm text-ink-secondary">
              <Icon name="attachment" className="h-3 w-3 shrink-0" />
              <span className="min-w-0 truncate text-ink-primary">{file.name}</span>
              {file.size ? <span className="shrink-0 tabular-nums text-ink-muted">{sizeOf(file.size)}</span> : null}
              <IconButton icon="close" label={t("mail.attachment.remove", { name: file.name })} size="inline" onClick={() => edit(setFiles)(files.filter((_, at) => at !== index))} />
            </li>
          ))}
        </ul>
      ) : null}
      {problems.length ? (
        <div role="alert" data-testid="send-checks" className="flex flex-col items-start gap-2 rounded-md border border-status-warning p-3">
          {problems.map((problem) => <p key={problem.check} className="text-md text-ink-primary">{problem.message}</p>)}
          {blocked ? null : <Button onClick={() => void checkThenSend(true)}>{t("mail.sendAnyway")}</Button>}
        </div>
      ) : null}
      {countdown !== null ? (
        <div role="status" className="flex items-center gap-3 rounded-md bg-surface-sunken p-3 text-md text-ink-primary">
          {t("mail.sending", { seconds: countdown })}
          <Button onClick={cancelSend}>{t("mail.undoSend")}</Button>
        </div>
      ) : null}
      {send.isError ? <ErrorState title={t("mail.sendFailed")} description={t("mail.sendFailed.kept", { message: messageOf(send.error) })} onRetry={deliver} /> : null}
      {dragging ? <p className="pointer-events-none absolute bottom-6 right-0 flex items-center gap-2 rounded-md bg-surface-sunken px-3 py-1 text-sm text-ink-secondary"><Icon name="attachment" className="h-3 w-3" />{t("mail.dropToAttach")}</p> : null}
      {save.isError ? <ErrorState title={t("mail.saveFailed")} description={messageOf(save.error)} /> : null}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" variant="primary" loading={send.isPending} disabled={generating || generationFailed || noRecipients || bad.length > 0 || countdown !== null}>
          {t("mail.send")}
        </Button>
        <BareInput ref={picker} data-testid="mail-attach-input" type="file" multiple aria-label={t("mail.attach")} className="sr-only" onChange={(event) => void addFiles(event.target.files)} />
        <IconButton icon="attachment" label={t("mail.attach")} disabled={generating || attach.isPending} onClick={() => picker.current?.click()} />
        <Menu
          label={t("mail.rewrite", { agent: lead })}
          trigger={<IconButton icon="agent" label={t("mail.rewrite", { agent: lead })} disabled={generating || rewrite.isPending || !words.trim()} />}
          items={[
            { id: "improve", label: t("mail.rewrite.improve"), onSelect: () => pen("improve") },
            { id: "shorter", label: t("mail.rewrite.shorter"), onSelect: () => pen("shorter") },
            { id: "friendlier", label: t("mail.rewrite.friendlier"), onSelect: () => pen("friendlier") },
            { id: "ask", label: t("mail.rewrite.ask", { agent: lead }), divider: true, onSelect: () => setAsking(true) },
          ]}
        />
        {rewrite.isPending ? <span role="status" className="text-sm text-ink-muted">{t("mail.rewrite.working", { agent: lead })}</span> : null}
        <span className="ml-auto text-sm tabular-nums text-ink-muted opacity-0 transition-opacity duration-fast group-hover/draft:opacity-100">
          {savedAt ? t("mail.savedAt", { time: savedAt.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) }) : null}
        </span>
        <IconButton icon="trash" label={t("mail.discard")} disabled={generating} onClick={() => void discard()} />
      </div>
    </form>
  );
}

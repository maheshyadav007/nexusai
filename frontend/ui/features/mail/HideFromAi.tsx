"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { command, query } from "@/ui/client/api";
import type { HideByRule, HiddenFromAi, MailRule } from "@/ui/client/contracts.generated";
import { useLeadName } from "@/ui/client/home";
import { useCategories, useToInbox, useWholeRulePreview } from "@/ui/client/mail";
import { Icon } from "@/ui/icons";
import { folderTree } from "@/ui/shell/customMail";
import { clashOf } from "@/ui/shell/NewFolder";
import { Button } from "@/ui/primitives/Button";
import { Checkbox } from "@/ui/primitives/Checkbox";
import { Field, type FieldStatus } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { SheetOption, StepSheet } from "@/ui/primitives/StepSheet";
import { Switch } from "@/ui/primitives/Switch";
import { useToast } from "@/ui/primitives/Toast";
import { hideSaid, KEPT_OWN } from "./hideSaid";
import { t } from "@/ui/strings";

// Everything the app shows that hiding changes, refreshed after it and after its Undo.
const CHANGED = ["threads", "thread", "categories", "mail-folders", "rules", "tasks", "reminders", "matters", "today"];

// Stands for a folder not made yet when asking what would move; no folder can have a /.
const NEW_FOLDER = "/new";

interface Asked { thread: number; reads: boolean }
const HideContext = createContext<(thread: number, reads?: boolean) => void>(() => undefined);

/** Opens "Hide from AI" for a conversation, from an email, a matter or the week; with reads, the
 *  same dialog the other way: "Let the AI read" for hidden mail. */
export const useHideFromAi = () => useContext(HideContext);

/** One place the dialog lives, so every screen that offers Hide from AI opens the same one. */
export function HideFromAiProvider({ children }: { children: ReactNode }) {
  const [asked, setAsked] = useState<Asked | null>(null);
  return (
    <HideContext.Provider value={(thread, reads = false) => setAsked({ thread, reads })}>
      {children}
      {asked ? <HideDialog thread={asked.thread} reads={asked.reads} onClose={() => setAsked(null)} /> : null}
    </HideContext.Provider>
  );
}

type Where = { kind: "group" } | { kind: "folder"; name: string } | { kind: "new" };

/** Mail › Folder › Name (PM-9): the subject's tags (all of them) and its senders (any of them),
 *  where they go in the group the click chose, and a name only for a new folder. One Undo after. */
function HideDialog({ thread, reads, onClose }: { thread: number; reads: boolean; onClose: () => void }) {
  const client = useQueryClient();
  const toast = useToast();
  const lead = useLeadName();
  const categories = useCategories();
  const toInbox = useToInbox();
  const preview = useQuery({ queryKey: ["hide-preview", thread], queryFn: () => query("mail.hide.preview", { thread }) });
  const seen = preview.data;
  const [step, setStep] = useState(0);
  const [tags, setTags] = useState<ReadonlySet<string>>(new Set());
  const [senders, setSenders] = useState<ReadonlySet<string>>(new Set());
  const [where, setWhere] = useState<Where>({ kind: "group" });
  const [name, setName] = useState("");
  const [priority, setPriority] = useState(false);
  const [existing, setExisting] = useState(true);
  // Starts on what was clicked: its first tag, or its sender when the subject has none.
  useEffect(() => {
    if (!seen) return;
    const first = seen.tags?.[0]?.value;
    setTags(new Set(first ? [first] : []));
    setSenders(new Set(!first && seen.senders?.[0] ? [seen.senders[0].value] : []));
  }, [seen]);
  const group = t(reads ? "nav.home.inbox" : "nav.home.kept", { agent: lead });
  const all = categories.data?.categories ?? [];
  const folders = folderTree(all, !reads);
  const picked = tags.size + senders.size > 0;
  const rule = useMemo<MailRule | null>(() => {
    if (!picked) return null;
    const conditions = [...[...tags].map((value) => ({ field: "tag" as const, value })), ...(senders.size ? [{ field: "sender_exact" as const, value: [...senders][0] ?? "", values: [...senders].slice(1) }] : [])];
    const category = where.kind === "folder" ? where.name : where.kind === "new" ? NEW_FOLDER : where.kind === "group" && !reads ? KEPT_OWN : null;
    return { name: reads ? "Let in: preview" : "Hidden: preview", enabled: true, match: "all", conditions, exceptions: [], actions: { category, skip_agent: !reads }, lets_in: reads } as MailRule;
  }, [tags, senders, where, reads, picked]);
  const counts = useWholeRulePreview(rule).data;
  // Only what would really move, by the same check as moving it.
  const moving = counts?.to_move ?? 0;
  const clean = name.trim().replace(/\s+/g, " ");
  const clash = clashOf(name, all, lead);
  // A name in use says Exists on the border; anything else wrong with it is said under it.
  const taken = Boolean(clean) && all.some((item) => item.name.toLocaleLowerCase() === clean.toLocaleLowerCase());
  const status: FieldStatus | undefined = !clean ? undefined : clash ? { label: t("folder.new.exists"), tone: "danger" } : { label: t("folder.new.available"), tone: "ok" };
  const refresh = () => Promise.all(CHANGED.map((key) => client.invalidateQueries({ queryKey: [key] })));
  const undo = useMutation({ mutationFn: (id: number) => command("mail.hide.undo", { undo: id }), onSettled: refresh });
  const failed = (error: Error) => toast({ title: error.message, tone: "danger" });
  const done = (result: HiddenFromAi, label: string, alone = false) => {
    void refresh();
    onClose();
    const title = reads ? t("hide.letIn.done", { name: label, group }) : t("hide.done", { name: label });
    toast({ ...(alone ? { title } : hideSaid(result, label, title)), action: { label: t("hide.undo"), run: () => undo.mutate(result.undo, { onError: failed }) } });
  };
  const label = [...[...tags].map((tag) => `[${tag}]`), ...[...senders].map((address) => seen?.senders?.find((item) => item.value === address)?.name || address)].join(", ");
  const hide = useMutation({
    mutationFn: () => {
      const input: HideByRule = { thread, tags: [...tags] as HideByRule["tags"], senders: [...senders] as HideByRule["senders"], reads, in_priority: priority, move_existing: existing, ...(where.kind === "folder" ? { folder: where.name } : {}), ...(where.kind === "new" ? { new_folder: clean } : {}) };
      return command("mail.hide.rule", input);
    },
    onSuccess: (result) => done(result, label),
  });
  // Only this conversation: the quick way each side already had.
  const alone = useMutation({
    mutationFn: () => (reads ? toInbox.mutateAsync({ id: thread }).then(() => null) : command("mail.hide", { thread, scope: "conversation" })),
    onSuccess: (result) => {
      if (result) return done(result, t("hide.thisConversation"), true);
      void refresh();
      onClose();
      toast({ title: t("mail.toInbox.done", { agent: lead }) });
    },
    onError: failed,
  });
  const toggle = (set: ReadonlySet<string>, value: string, change: (next: ReadonlySet<string>) => void) => {
    const next = new Set(set);
    if (!next.delete(value)) next.add(value);
    change(next);
  };
  const go = (next: Where) => {
    setWhere(next);
    if (next.kind !== "new") return;
    setName((current) => current || [...tags][0] || seen?.senders?.find((item) => senders.has(item.value))?.name || "");
    setStep(2);
  };
  const ready = picked && (where.kind !== "new" || (Boolean(clean) && !clash));
  const heading = (text: string, how: string) => <p className="mx-3 mb-1 mt-2 text-sm text-ink-muted">{text} <span className="text-ink-faint">· {how}</span></p>;
  const failure = hide.error?.message;
  return (
    <StepSheet title={t(reads ? "mail.toInbox" : "hide.title")} description={t("hide.into", { group })} testId="hide-from-ai" open onOpenChange={(open) => { if (!open) onClose(); }} step={step} onStep={setStep} steps={[
      { name: t("folder.new.step.mail"), content: !seen ? <Skeleton className="h-6 w-full" /> : (
        <div className="flex flex-col">
          {seen.tags?.length ? heading(t("hide.tags"), t("hide.allOf")) : null}
          {seen.tags?.map((item) => <SheetOption key={item.value} multiple picked={tags.has(item.value)} onPick={() => toggle(tags, item.value, setTags)} label={<span className="rounded-sm bg-surface-sunken px-1">[{item.value}]</span>} note={(item.conversations ?? 0).toLocaleString()} />)}
          {seen.senders?.length ? heading(t("hide.senders"), t("hide.anyOf")) : null}
          {seen.senders?.map((item) => <SheetOption key={item.value} multiple picked={senders.has(item.value)} onPick={() => toggle(senders, item.value, setSenders)} label={<>{item.name} <span className="text-sm text-ink-faint">{item.value}</span></>} note={(item.conversations ?? 0).toLocaleString()} />)}
        </div>
      ) },
      { name: t("hide.step.folder"), disabled: !picked, content: (
        <div role="radiogroup" aria-label={t("hide.step.folder")} className="flex flex-col">
          <SheetOption multiple={false} picked={where.kind === "group"} onPick={() => go({ kind: "group" })} lead={<Icon name={reads ? "readByAi" : "keptFromAi"} className="h-4 w-4 text-ink-muted" />} label={group} note={t("hide.noFolder")} />
          {folders.map((row) => <SheetOption key={row.item.name} indent multiple={false} picked={where.kind === "folder" && where.name === row.item.name} onPick={() => go({ kind: "folder", name: row.item.name })} lead={<Icon name="folder" className="h-4 w-4 text-ink-muted" />} label={row.item.name} />)}
          <SheetOption multiple={false} picked={where.kind === "new"} onPick={() => go({ kind: "new" })} lead={<Icon name="add" className="h-4 w-4 text-ink-muted" />} label={t("hide.newFolder")} note={<Icon name="chevronRight" className="h-4 w-4" />} />
        </div>
      ) },
      { name: t("folder.new.step.name"), disabled: where.kind !== "new", content: (
        <div className="flex flex-col gap-4">
          <Field label={t("categories.name")} {...(status ? { status } : {})} {...(clash && !taken ? { error: clash } : {})}>
            {({ invalid, ...control }) => <Input invalid={invalid} ok={status?.tone === "ok"} value={name} maxLength={64} onChange={(event) => setName(event.target.value)} {...control} />}
          </Field>
          <Switch label={t("categories.priority")} checked={priority} onChange={setPriority} />
        </div>
      ) },
    ]} footer={(
      <>
        {step === 0 ? (
          <span className="min-w-0 flex-1"><Button variant="quiet" size="inline" className="underline" loading={alone.isPending} onClick={() => alone.mutate()}>{t("hide.only")}</Button></span>
        ) : (
          <span className={`min-w-0 flex-1 ${moving > 0 ? "" : "invisible"}`}><Checkbox label={t("folder.new.moveNow", { count: moving.toLocaleString() })} checked={existing} onChange={setExisting} /></span>
        )}
        {failure ? <span role="alert" className="text-sm text-status-danger">{failure}</span> : null}
        {step > 0 ? <Button variant="quiet" onClick={() => setStep(step === 2 ? 1 : 0)}>{t("steps.back")}</Button> : null}
        {step === 0 ? <Button variant="primary" disabled={!picked} onClick={() => setStep(1)}>{t("steps.next")}</Button> : (
          <Button variant="primary" disabled={!ready} loading={hide.isPending} onClick={() => hide.mutate()}>{t(where.kind === "new" ? (reads ? "hide.letIn.create" : "hide.create") : reads ? "hide.letIn" : "hide.go")}</Button>
        )}
      </>
    )} />
  );
}

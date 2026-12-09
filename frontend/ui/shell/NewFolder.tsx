"use client";

import { useLeadName } from "@/ui/client/home";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ApiRequestError, command } from "@/ui/client/api";
import type { MailCategory, MailRule, RuleCondition, RuleExample, SaveCategory } from "@/ui/client/contracts.generated";
import { useCategories, useRuleMatches, useSaveCategory, useWholeRulePreview } from "@/ui/client/mail";
import { Button } from "@/ui/primitives/Button";
import { Checkbox } from "@/ui/primitives/Checkbox";
import { ChipInput } from "@/ui/primitives/ChipInput";
import { Dialog } from "@/ui/primitives/Dialog";
import { Field, type FieldStatus } from "@/ui/primitives/Field";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input, Textarea } from "@/ui/primitives/Input";
import { Popover } from "@/ui/primitives/Popover";
import { Segmented } from "@/ui/primitives/Segmented";
import { Select } from "@/ui/primitives/Select";
import { Tabs } from "@/ui/primitives/Tabs";
import { useToast } from "@/ui/primitives/Toast";
import { t, tn, type StringKey } from "@/ui/strings";
import { categoryHref, folderTree, keptFromAi } from "./customMail";

/** Where a new folder goes: the top of a home, or inside a folder. */
export type Inside = "home:reads" | "home:kept" | `folder:${string}`;

// Subject first, then who it's from, then the rest (decided 2026-12-09).
const FIELDS: readonly { value: RuleCondition["field"]; label: StringKey }[] = [
  { value: "subject_prefix", label: "folder.new.f.subjectPrefix" },
  { value: "subject", label: "folder.new.f.subject" },
  { value: "subject_words", label: "folder.new.f.subjectWords" },
  { value: "sender", label: "folder.new.f.sender" },
  { value: "to", label: "folder.new.f.to" },
  { value: "has_attachment", label: "folder.new.f.attachment" },
  { value: "tag", label: "folder.new.f.tag" },
  { value: "body", label: "folder.new.f.body" },
  { value: "header", label: "folder.new.f.header" },
];
// The names the homes and the Priority view have, and the homes' names before, which no folder can
// take: the server refuses them too, so they're refused as they're typed.
const RESERVED = ["nav.home.inbox", "nav.home.kept", "nav.priority", "nav.home.before.inbox", "nav.home.before.keptFromAi", "nav.home.before.readByAi", "nav.home.before.hiddenFromAi"] as const;
// How long typing settles before the matching mail is counted.
const COUNT_AFTER_MS = 400;
// Room kept for this many lines, so adding one doesn't move what's below.
const LINES_KEPT = 3;
const MOST_LINES = 10;

/** One line of a rule: a field and its values (any one is enough), or an Unless line. */
interface Line {
  field: RuleCondition["field"];
  values: string[];
  header: string;
  unless: boolean;
}
const line = (field: RuleCondition["field"] = "subject_prefix", unless = false): Line => ({ field, values: [], header: "", unless });

const toCondition = (item: Line): RuleCondition => ({ field: item.field, value: item.values[0] ?? "", values: item.values.slice(1), ...(item.field === "header" ? { header: item.header } : {}) });
const filled = (item: Line) => item.field === "has_attachment" || item.values.some((value) => value.trim());

/** Whether a name is free anywhere in the tree, whatever its case, and if not, where it's used. */
export function clashOf(name: string, categories: readonly MailCategory[], agent: string): string | null {
  const clean = name.trim().replace(/\s+/g, " ").toLocaleLowerCase();
  if (!clean) return null;
  if (RESERVED.some((key) => t(key, { agent }).toLocaleLowerCase() === clean)) return t("folder.new.reserved", { name: name.trim() });
  if (clean.includes("/")) return t("folder.new.slash");
  const taken = categories.find((item) => !item.proposed && item.name.toLocaleLowerCase() === clean);
  if (!taken) return null;
  const where = taken.parent ? t("folder.new.under", { name: taken.parent }) : t(keptFromAi(taken) ? "folder.new.inKept" : "folder.new.inInbox", { agent });
  return t("folder.new.taken", { name: taken.name, where });
}

/** Every place a folder can go: each home, then the folders in it, set in by depth. */
function places(categories: readonly MailCategory[], agent: string) {
  const nested = (kept: boolean) => folderTree(categories, kept).map((row) => ({ value: `folder:${row.item.name}`, label: `${" ".repeat(row.depth + 1)}${row.item.name}` }));
  return [{ value: "home:reads", label: t("nav.home.inbox", { agent }) }, ...nested(false), { value: "home:kept", label: t("nav.home.kept") }, ...nested(true)];
}

/** One rule line: what to look at, its values as chips, and a way to take it out. */
function RuleLine({ item, first, onChange, onRemove, hidden = false }: { item: Line; first: boolean; onChange: (next: Partial<Line>) => void; onRemove: () => void; hidden?: boolean }) {
  const label = t((FIELDS.find((field) => field.value === item.field) ?? FIELDS[0]!).label);
  return (
    <li aria-hidden={hidden || undefined} inert={hidden || undefined} className={`flex items-stretch rounded-md border border-line-strong bg-surface-raised ${hidden ? "invisible" : ""}`}>
      {item.unless ? <span className="flex items-center pl-3 text-sm text-ink-muted">{t("folder.new.unless")}</span> : null}
      <span className="shrink-0 border-r border-line-subtle">
        <Select bare label={t("folder.new.field")} value={item.field} options={FIELDS.map((field) => ({ value: field.value, label: t(field.label) }))} onChange={(field) => onChange({ field: field as RuleCondition["field"] })} />
      </span>
      {item.field === "header" ? <span className="w-thumb shrink-0 border-r border-line-subtle"><Input aria-label={t("folder.new.headerName")} placeholder={t("folder.new.headerName")} value={item.header} maxLength={100} onChange={(event) => onChange({ header: event.target.value })} className="h-full border-0" /></span> : null}
      {item.field === "has_attachment" ? <span className="min-w-0 flex-1" /> : <ChipInput label={label} values={item.values} onChange={(values) => onChange({ values })} placeholder={t(item.field === "sender" || item.field === "to" ? "folder.new.placeholder.sender" : "folder.new.placeholder.text")} more={t("folder.new.or")} autoFocus={first && !hidden} />}
      <span className="flex items-center pr-1">
        <IconButton icon="close" label={t("folder.new.removeLine")} onClick={onRemove} />
      </span>
    </li>
  );
}

/** One list in View: each conversation with who wrote last and when. */
function Caught({ items }: { items: readonly RuleExample[] }) {
  if (!items.length) return <p className="py-3 text-sm text-ink-muted">{t("folder.new.tab.empty")}</p>;
  return (
    <ul className="flex max-h-modal-height flex-col overflow-y-auto">
      {items.map((item) => (
        <li key={item.thread} className="flex flex-col gap-px border-b border-line-subtle py-2 last:border-b-0">
          <span className="truncate text-md text-ink-primary">{item.subject}</span>
          <span className="truncate text-sm text-ink-muted">{item.named ?? item.sender}</span>
        </li>
      ))}
    </ul>
  );
}

/** One dialog for every new folder, on either side: its name, where it goes (which decides
 *  whether the AI reads it), and what fills it: a rule, or the lead agent from a description. */
export function NewFolder({ open, onOpenChange, inside = "home:reads", onMade }: { open: boolean; onOpenChange: (open: boolean) => void; inside?: Inside; onMade?: (name: string) => void }) {
  const router = useRouter();
  const toast = useToast();
  const lead = useLeadName();
  const categories = useCategories();
  const save = useSaveCategory();
  const all = categories.data?.categories ?? [];
  const [name, setName] = useState("");
  const [place, setPlace] = useState<string>(inside);
  const [mode, setMode] = useState<"smart" | "exact">("exact");
  const [description, setDescription] = useState("");
  const [lines, setLines] = useState<Line[]>([line()]);
  const [priority, setPriority] = useState(true);
  const [existing, setExisting] = useState(true);
  const [sortOld, setSortOld] = useState(false);
  const [viewing, setViewing] = useState(false);
  const [counted, setCounted] = useState<Line[]>([]);
  useEffect(() => {
    if (!open) return;
    setName("");
    setPlace(inside);
    setDescription("");
    setLines([line()]);
    setExisting(true);
    setSortOld(false);
    save.reset();
  }, [open, inside]);
  const parentName = place.startsWith("folder:") ? place.slice("folder:".length) : null;
  const parent = parentName ? all.find((item) => item.name === parentName) : undefined;
  const kept = place === "home:kept" || Boolean(parent && keptFromAi(parent));
  // Kept from the AI, the lead agent can't decide: it doesn't read that mail.
  const chosen = kept ? "exact" : mode;
  useEffect(() => setPriority(!kept), [kept]);
  useEffect(() => {
    const timer = window.setTimeout(() => setCounted(lines), COUNT_AFTER_MS);
    return () => window.clearTimeout(timer);
  }, [lines]);
  const clean = name.trim().replace(/\s+/g, " ");
  const rule = useMemo<MailRule | null>(() => {
    const conditions = counted.filter((item) => !item.unless && filled(item)).map(toCondition);
    if (chosen !== "exact" || !conditions.length) return null;
    const exceptions = counted.filter((item) => item.unless && filled(item)).map(toCondition);
    return { name: "preview", enabled: true, match: "all", conditions: conditions as MailRule["conditions"], exceptions, actions: { category: clean || null, skip_agent: kept } } as MailRule;
  }, [counted, chosen, clean, kept]);
  const preview = useWholeRulePreview(rule);
  const matches = useRuleMatches(rule, viewing);
  const clash = clashOf(name, all, lead);
  const taken = Boolean(clean) && Boolean(clash) && all.some((item) => item.name.toLocaleLowerCase() === clean.toLocaleLowerCase());
  const status: FieldStatus | undefined = !clean ? undefined : clash ? { label: t("folder.new.exists"), tone: "danger" } : { label: t("folder.new.available"), tone: "ok" };
  const conditions = lines.filter((item) => !item.unless && filled(item));
  const failed = save.error instanceof ApiRequestError ? save.error.detail.message : save.error?.message;
  const ready = Boolean(clean) && !clash && (chosen === "smart" ? Boolean(description.trim()) : conditions.length > 0);
  const change = (index: number, next: Partial<Line>) => setLines((list) => list.map((item, at) => (at === index ? { ...item, ...next } : item)));
  const submit = () => {
    const input: SaveCategory = {
      name: clean,
      parent: parentName,
      ai_reads: !kept,
      mode: chosen,
      description: chosen === "smart" ? description.trim() : "",
      conditions: (chosen === "exact" ? conditions.map(toCondition) : []) as SaveCategory["conditions"],
      exceptions: (chosen === "exact" ? lines.filter((item) => item.unless && filled(item)).map(toCondition) : []) as SaveCategory["exceptions"],
      in_priority: priority,
      file_existing: chosen === "exact" && existing,
    };
    save.mutate(input, {
      onSuccess: (result) => {
        // Sorting older mail by description is the lead agent's work, asked for only when ticked.
        if (chosen === "smart" && sortOld) void command("categories.sort", { name: clean, confirm: true });
        onOpenChange(false);
        toast({ title: result.filed ? tn("folder.new.made.filed", result.filed, { name: clean }) : t("folder.new.made", { name: clean }) });
        if (onMade) onMade(clean);
        else router.push(categoryHref(clean));
      },
    });
  };
  const counts = preview.data;
  const spare = Math.max(0, LINES_KEPT - lines.length);
  return (
    <Dialog title={t("folder.new.title")} open={open} onOpenChange={onOpenChange}>
      <form className="flex flex-col gap-5" onSubmit={(event) => { event.preventDefault(); if (ready && !save.isPending) submit(); }}>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t("categories.name")} {...(status ? { status } : {})} {...(clash && !taken ? { error: clash } : {})}>
            {({ invalid, ...control }) => <Input invalid={invalid} ok={status?.tone === "ok"} value={name} maxLength={64} onChange={(event) => setName(event.target.value)} {...control} />}
          </Field>
          <Field label={t("folder.new.inside")}>
            {({ id, ...control }) => <Select id={id} {...(control["aria-describedby"] ? { describedBy: control["aria-describedby"] } : {})} value={place} options={places(all, lead)} onChange={setPlace} />}
          </Field>
        </div>
        <div className="flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-md font-medium text-ink-primary">{t("folder.new.filedBy")}</span>
            <Segmented label={t("folder.new.filedBy")} hideLabel value={chosen} options={[{ value: "exact", label: t("folder.new.byRule") }, { value: "smart", label: t("folder.new.byAgent", { agent: lead }), disabled: kept }]} onChange={setMode} />
          </div>
          {/* The same room in both ways of filing, so switching moves nothing below. */}
          <div className="relative">
            <div aria-hidden={chosen === "smart" || undefined} inert={chosen === "smart" || undefined} className={`flex flex-col gap-2 ${chosen === "smart" ? "invisible" : ""}`}>
              <ul className="flex flex-col gap-2">
                {lines.map((item, index) => (
                  <RuleLine key={index} item={item} first={index === 0 && chosen === "exact"} onChange={(next) => change(index, next)} onRemove={() => setLines((list) => (list.length > 1 ? list.filter((_, at) => at !== index) : [line()]))} />
                ))}
                {Array.from({ length: spare }, (_, index) => <RuleLine key={`spare-${index}`} item={line()} first={false} hidden onChange={() => undefined} onRemove={() => undefined} />)}
              </ul>
              <div className="flex gap-3">
                <Button variant="quiet" className="py-px" disabled={lines.length >= MOST_LINES} onClick={() => setLines((list) => [...list, line("subject")])}>{t("folder.new.and")}</Button>
                <Button variant="quiet" className="py-px" disabled={lines.length >= MOST_LINES} onClick={() => setLines((list) => [...list, line("subject", true)])}>{t("folder.new.addUnless")}</Button>
              </div>
            </div>
            {chosen === "smart" ? (
              <Textarea aria-label={t("folder.new.describeLabel")} placeholder={t("folder.new.describePlaceholder")} value={description} maxLength={500} autoFocus onChange={(event) => setDescription(event.target.value)} className="absolute inset-0 h-full resize-none" />
            ) : null}
          </div>
          {kept ? <p className="text-sm text-ink-muted">{t("folder.new.agentOff", { agent: lead })}</p> : null}
        </div>
        {chosen === "exact" ? (
          <div className="flex items-center justify-between gap-3 rounded-md bg-surface-sunken px-4 py-3" role="status">
            <span className="text-md tabular-nums text-ink-secondary">
              {!rule ? t("folder.new.count.waiting") : !counts ? t("folder.new.count.counting") : !counts.conversations ? t("folder.new.noMatch") : (
                <>
                  <b className="font-medium text-ink-primary">{counts.conversations.toLocaleString()}</b>{` ${t("folder.new.match", { count: "" }).trim()} · `}
                  <b className="font-medium text-ink-primary">{(counts.to_move ?? 0).toLocaleString()}</b>{` ${t("folder.new.toMove", { count: "" }).trim()}`}
                  {kept && counts.named ? <>{" · "}<b className="font-medium text-ink-primary">{counts.named.toLocaleString()}</b>{` ${t("folder.new.mentionYou", { count: "" }).trim()}`}</> : null}
                </>
              )}
            </span>
            {counts?.conversations ? (
              <Popover label={t("folder.new.viewTitle")} size="panel" open={viewing} onOpenChange={setViewing} trigger={<Button variant="quiet" className="py-px underline">{t("folder.new.view")}</Button>}>
                <Tabs label={t("folder.new.viewTitle")} tabs={[
                  { value: "move", label: t("folder.new.tab.toMove"), content: <Caught items={matches.data?.to_move ?? []} /> },
                  { value: "here", label: t("folder.new.tab.here"), content: <Caught items={matches.data?.here ?? []} /> },
                  ...(kept ? [{ value: "named", label: t("folder.new.tab.named"), content: <Caught items={matches.data?.named ?? []} /> }] : []),
                ]} />
              </Popover>
            ) : null}
          </div>
        ) : null}
        <div className="flex flex-col gap-3">
          {chosen === "exact" ? <Checkbox label={t("folder.new.moveExisting")} checked={existing} onChange={setExisting} /> : (
            <span className="flex items-center gap-2">
              <Checkbox label={t("folder.new.sortExisting")} checked={sortOld} onChange={setSortOld} />
              <span className="text-sm text-ink-muted">{t("folder.new.usesPlan")}</span>
            </span>
          )}
          <Checkbox label={t("categories.priority")} checked={priority} onChange={setPriority} />
        </div>
        {failed ? <p role="alert" className="text-sm text-status-danger">{failed}</p> : null}
        <div className="flex items-center justify-end gap-2 border-t border-line-subtle pt-4">
          <Button variant="quiet" onClick={() => onOpenChange(false)}>{t("folder.new.cancel")}</Button>
          <Button type="submit" variant="primary" loading={save.isPending} disabled={!ready}>{t("folder.new.create")}</Button>
        </div>
      </form>
    </Dialog>
  );
}

"use client";

import { useLeadName } from "@/ui/client/home";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiRequestError, command } from "@/ui/client/api";
import type { MailCategory, MailRule, RuleCondition, RuleExample, SaveCategory } from "@/ui/client/contracts.generated";
import { useCategories, useRuleMatches, useRules, useSaveCategory, useUpdateCategory, useWholeRulePreview } from "@/ui/client/mail";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { Checkbox } from "@/ui/primitives/Checkbox";
import { ChipInput } from "@/ui/primitives/ChipInput";
import { Dialog } from "@/ui/primitives/Dialog";
import { Field, type FieldStatus } from "@/ui/primitives/Field";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input, Textarea } from "@/ui/primitives/Input";
import { Reveal } from "@/ui/primitives/Motion";
import { Segmented } from "@/ui/primitives/Segmented";
import { SheetOption, StepSheet } from "@/ui/primitives/StepSheet";
import { Switch } from "@/ui/primitives/Switch";
import { Select } from "@/ui/primitives/Select";
import { Tabs } from "@/ui/primitives/Tabs";
import { useToast } from "@/ui/primitives/Toast";
import { t, tn, type StringKey } from "@/ui/strings";
import { ancestors, categoryHref, folderTree, keptFromAi, SENDERS_HREF } from "./customMail";

/** Where a new folder goes: the top of a home, or inside a folder. */
export type Inside = "home:reads" | "home:kept" | `folder:${string}`;

// Subject first, then who it's from, then the rest (decided 2026-12-09).
const FIELDS: readonly { value: RuleCondition["field"]; label: StringKey }[] = [
  { value: "subject_prefix", label: "folder.new.f.subjectPrefix" },
  { value: "subject", label: "folder.new.f.subject" },
  { value: "subject_words", label: "folder.new.f.subjectWords" },
  { value: "sender", label: "folder.new.f.sender" },
  { value: "sender_exact", label: "folder.new.f.senderExact" },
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
export function clashOf(name: string, categories: readonly MailCategory[], agent: string, keep?: string): string | null {
  const clean = name.trim().replace(/\s+/g, " ").toLocaleLowerCase();
  if (!clean || clean === keep?.toLocaleLowerCase()) return null;
  if (RESERVED.some((key) => t(key, { agent }).toLocaleLowerCase() === clean)) return t("folder.new.reserved", { name: name.trim() });
  if (clean.includes("/")) return t("folder.new.slash");
  const taken = categories.find((item) => !item.proposed && item.name.toLocaleLowerCase() === clean);
  if (!taken) return null;
  const where = taken.parent ? t("folder.new.under", { name: taken.parent }) : t(keptFromAi(taken) ? "folder.new.inKept" : "folder.new.inInbox", { agent });
  return t("folder.new.taken", { name: taken.name, where });
}

/** Every place a folder can go: each home, then the folders in it, set in by depth. A folder being
 *  edited can't go inside itself, nor inside anything under it. */
function places(categories: readonly MailCategory[], agent: string, self?: string) {
  const inside = new Set(self ? [self, ...categories.filter((item) => ancestors(categories, item.name).includes(self)).map((item) => item.name)] : []);
  const nested = (kept: boolean) => folderTree(categories, kept).filter((row) => !inside.has(row.item.name)).map((row) => ({ value: `folder:${row.item.name}`, label: `${" ".repeat(row.depth + 1)}${row.item.name}` }));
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
  if (!items.length) return <p className="h-thumb-wide py-3 text-sm text-ink-muted">{t("folder.new.tab.empty")}</p>;
  return (
    <ul className="flex h-thumb-wide flex-col overflow-y-auto">
      {items.map((item) => (
        <li key={item.thread} className="flex flex-col gap-px border-b border-line-subtle py-2 last:border-b-0">
          <span className="truncate text-md text-ink-primary">{item.subject}</span>
          <span className="truncate text-sm text-ink-muted">{item.named ?? item.sender}</span>
        </li>
      ))}
    </ul>
  );
}

const toLine = (condition: RuleCondition, unless: boolean): Line => ({ field: condition.field, values: [condition.value ?? "", ...(condition.values ?? [])].filter((value) => value.trim()), header: condition.header ?? "", unless });

/** Where a folder is now, as Inside names it. */
const placeOf = (item: MailCategory): string => (item.parent ? `folder:${item.parent}` : keptFromAi(item) ? "home:kept" : "home:reads");

/** One dialog for making a folder and for changing one, on either side: its name, where it goes
 *  (which decides whether the AI reads it), and what fills it: a rule, or the lead agent from a
 *  description. With category it edits that folder, filled in as it is. */
export function NewFolder({ open, onOpenChange, inside = "home:reads", onMade, category, onRenamed }: { open: boolean; onOpenChange: (open: boolean) => void; inside?: Inside; onMade?: (name: string) => void; category?: MailCategory; onRenamed?: (name: string) => void }) {
  const router = useRouter();
  const toast = useToast();
  const lead = useLeadName();
  const categories = useCategories();
  const save = useSaveCategory();
  const update = useUpdateCategory();
  const rules = useRules();
  const all = categories.data?.categories ?? [];
  const ownRule = category ? (rules.data?.rules ?? []).find((rule) => rule.name === `Category: ${category.name}`) : undefined;
  // Senders the Sort page filed here, each by its own rule: shown, changed there.
  const senders = category ? (rules.data?.rules ?? []).filter((rule) => rule.actions.category === category.name && rule !== ownRule).length : 0;
  const writing = category ? update : save;
  const [name, setName] = useState("");
  const [place, setPlace] = useState<string>(inside);
  const [mode, setMode] = useState<"smart" | "exact">("exact");
  const [description, setDescription] = useState("");
  const [lines, setLines] = useState<Line[]>([line()]);
  const [priority, setPriority] = useState(true);
  const [existing, setExisting] = useState(true);
  const [sortOld, setSortOld] = useState(false);
  const [viewing, setViewing] = useState(false);
  // Making a folder goes Mail › Inside › Name; editing one stays one form.
  const [step, setStep] = useState(0);
  // Inside opens folded: only the group and folders holding the pick are open.
  const [openHomes, setOpenHomes] = useState<ReadonlySet<"reads" | "kept">>(new Set());
  const [openFolders, setOpenFolders] = useState<ReadonlySet<string>>(new Set());
  const placeList = useRef<HTMLDivElement>(null);
  const [counted, setCounted] = useState<{ lines: Line[]; name: string }>({ lines: [], name: "" });
  useEffect(() => {
    if (!open) return;
    setName(category?.name ?? "");
    setPlace(category ? placeOf(category) : inside);
    setMode(category?.mode === "smart" ? "smart" : "exact");
    setDescription(category?.mode === "smart" ? (category.description ?? "") : "");
    const own = ownRule ? [...ownRule.conditions.map((item) => toLine(item, false)), ...(ownRule.exceptions ?? []).map((item) => toLine(item, true))] : [];
    setLines(own.length ? own : [line()]);
    setExisting(true);
    setSortOld(false);
    setViewing(false);
    setStep(0);
    const start = category ? placeOf(category) : inside;
    const startFolder = start.startsWith("folder:") ? start.slice("folder:".length) : null;
    const startItem = startFolder ? all.find((item) => item.name === startFolder) : undefined;
    setOpenHomes(new Set([start === "home:kept" || (startItem && keptFromAi(startItem)) ? "kept" : "reads"]));
    setOpenFolders(new Set(startFolder ? ancestors(all, startFolder) : []));
    writing.reset();
  }, [open, inside, category?.name, Boolean(ownRule)]);
  const parentName = place.startsWith("folder:") ? place.slice("folder:".length) : null;
  const parent = parentName ? all.find((item) => item.name === parentName) : undefined;
  const kept = place === "home:kept" || Boolean(parent && keptFromAi(parent));
  // Kept from the AI, the lead agent can't decide: it doesn't read that mail.
  const chosen = kept ? "exact" : mode;
  const clean = name.trim().replace(/\s+/g, " ");
  // A new folder shows in Priority unless it's kept; an edited one keeps its own setting.
  useEffect(() => setPriority(category ? category.in_priority : !kept), [kept, category?.name, open]);
  useEffect(() => {
    // The name waits too: each change asks the server to check every email again.
    const timer = window.setTimeout(() => setCounted({ lines, name: clean }), COUNT_AFTER_MS);
    return () => window.clearTimeout(timer);
  }, [lines, clean]);
  const rule = useMemo<MailRule | null>(() => {
    const conditions = counted.lines.filter((item) => !item.unless && filled(item)).map(toCondition);
    if (chosen !== "exact" || !conditions.length) return null;
    const exceptions = counted.lines.filter((item) => item.unless && filled(item)).map(toCondition);
    // Until it's saved, an edited folder's mail is under its old name.
    return { name: "preview", enabled: true, match: "all", conditions: conditions as MailRule["conditions"], exceptions, actions: { category: category?.name ?? (counted.name || null), skip_agent: kept } } as MailRule;
  }, [counted, chosen, kept, category?.name]);
  const preview = useWholeRulePreview(rule);
  const matches = useRuleMatches(rule, viewing);
  const clash = clashOf(name, all, lead, category?.name);
  const taken = Boolean(clean) && Boolean(clash) && all.some((item) => item.name.toLocaleLowerCase() === clean.toLocaleLowerCase());
  const status: FieldStatus | undefined = !clean || clean === category?.name ? undefined : clash ? { label: t("folder.new.exists"), tone: "danger" } : { label: t("folder.new.available"), tone: "ok" };
  const conditions = lines.filter((item) => !item.unless && filled(item));
  const failed = writing.error instanceof ApiRequestError ? writing.error.detail.message : writing.error?.message;
  // A folder its senders' own rules fill can be saved with no lines of its own.
  const ready = Boolean(clean) && !clash && (chosen === "smart" ? Boolean(description.trim()) : conditions.length > 0 || (Boolean(category) && senders > 0));
  const change = (index: number, next: Partial<Line>) => setLines((list) => list.map((item, at) => (at === index ? { ...item, ...next } : item)));
  const exceptions = (chosen === "exact" ? lines.filter((item) => item.unless && filled(item)).map(toCondition) : []) as SaveCategory["exceptions"];
  const sortLater = () => {
    // Sorting older mail by description is the lead agent's work, asked for only when ticked.
    if (chosen === "smart" && sortOld) void command("categories.sort", { name: clean, confirm: true });
  };
  const applyEdit = () => {
    if (!category) return;
    const moved = place !== placeOf(category);
    update.mutate({
      name: category.name,
      ...(clean !== category.name ? { new_name: clean } : {}),
      ...(priority !== category.in_priority ? { in_priority: priority } : {}),
      ...(moved ? { parent: parentName ?? "", ai_reads: !kept } : {}),
      ...(chosen === "smart" ? { mode: "smart" as const, description: description.trim() } : !conditions.length ? {} : { conditions: conditions.map(toCondition) as SaveCategory["conditions"], exceptions, file_existing: existing }),
    }, {
      onSuccess: () => {
        sortLater();
        onOpenChange(false);
        toast({ title: t("menu.categoryUpdated") });
        if (clean !== category.name) onRenamed?.(clean);
      },
    });
  };
  const submit = () => {
    if (category) return applyEdit();
    const input: SaveCategory = {
      name: clean,
      parent: parentName,
      ai_reads: !kept,
      mode: chosen,
      description: chosen === "smart" ? description.trim() : "",
      conditions: (chosen === "exact" ? conditions.map(toCondition) : []) as SaveCategory["conditions"],
      exceptions,
      in_priority: priority,
      file_existing: chosen === "exact" && existing,
    };
    save.mutate(input, {
      onSuccess: (result) => {
        sortLater();
        onOpenChange(false);
        const title = result.filed ? tn("folder.new.made.filed", result.filed, { name: clean }) : t("folder.new.made", { name: clean });
        // Where it was made from stays in view; the notice is the way into the new folder.
        toast(onMade ? { title, action: { label: t("menu.open"), run: () => router.push(categoryHref(clean)) } } : { title });
        if (onMade) onMade(clean);
        else router.push(categoryHref(clean));
      },
    });
  };
  // On Inside, the pick is scrolled into the middle of the list; only up and down, never sideways.
  useEffect(() => {
    if (step !== 1) return;
    const picked = placeList.current?.querySelector<HTMLElement>('[aria-checked="true"]');
    const pane = picked?.closest("section");
    if (!picked || !pane) return;
    const at = picked.getBoundingClientRect().top - pane.getBoundingClientRect().top;
    pane.scrollTop += at - (pane.clientHeight - picked.offsetHeight) / 2;
  }, [step]);
  const counts = preview.data;
  const named = Boolean(category || counted.name);
  const spare = Math.max(0, LINES_KEPT - lines.length);
  if (!category) {
    const mailReady = chosen === "smart" ? Boolean(description.trim()) : conditions.length > 0;
    const moving = named ? counts?.to_move ?? 0 : counts?.conversations ?? 0;
    const showMove = step > 0 && (chosen === "smart" ? mailReady : moving > 0);
    const flip = <T,>(set: ReadonlySet<T>, key: T) => { const next = new Set(set); if (next.has(key)) next.delete(key); else next.add(key); return next; };
    const placeRows = (keptSide: boolean) => {
      const home = keptSide ? "kept" : "reads";
      const homeName = t(keptSide ? "nav.home.kept" : "nav.home.inbox", { agent: lead });
      const open = openHomes.has(home);
      const inHome = folderTree(all, keptSide).filter((row) => row.depth === 0).length;
      return [
        <SheetOption key={`home:${home}`} multiple={false} picked={place === `home:${home}`} disabled={keptSide && chosen === "smart"} onPick={() => setPlace(`home:${home}`)} lead={<Icon name={keptSide ? "keptFromAi" : "readByAi"} className="h-4 w-4 text-ink-muted" />} label={homeName} note={open || !inHome ? t("folder.new.topLevel") : tn("folder.new.folders", inHome)} {...(inHome ? { fold: { open, toggle: () => setOpenHomes(flip(openHomes, home)), label: t("folder.new.unfold", { name: homeName }) } } : {})} />,
        // shortcut: one indent for every depth; deeper folders are rare, set them in by depth if they aren't.
        ...(open ? folderTree(all, keptSide, openFolders) : []).map((row) => (
          <SheetOption key={row.item.name} indent multiple={false} picked={place === `folder:${row.item.name}`} disabled={keptSide && chosen === "smart"} onPick={() => setPlace(`folder:${row.item.name}`)} lead={<Icon name="folder" className="h-4 w-4 text-ink-muted" />} label={row.item.name} {...(row.children ? { fold: { open: openFolders.has(row.item.name), toggle: () => setOpenFolders(flip(openFolders, row.item.name)), label: t("folder.new.unfold", { name: row.item.name }) } } : {})} />
        )),
      ];
    };
    return (
      <StepSheet title={t("folder.new.title")} testId="new-folder" open={open} onOpenChange={onOpenChange} step={step} onStep={setStep} steps={[
        { name: t("folder.new.step.mail"), content: (
          <div className="flex flex-col gap-3">
            <Segmented label={t("folder.new.filedBy")} hideLabel value={chosen} options={[{ value: "exact", label: t("folder.new.byRule") }, { value: "smart", label: t("folder.new.byAgent", { agent: lead }), disabled: kept }]} onChange={setMode} />
            {chosen === "exact" ? (
              <>
                <ul className="flex flex-col gap-2">
                  {lines.map((item, index) => (
                    <RuleLine key={index} item={item} first={index === 0 && step === 0} onChange={(next) => change(index, next)} onRemove={() => setLines((list) => (list.length > 1 ? list.filter((_, at) => at !== index) : [line()]))} />
                  ))}
                </ul>
                <div className="flex gap-3">
                  <Button variant="quiet" className="py-px" disabled={lines.length >= MOST_LINES} onClick={() => setLines((list) => [...list, line("subject")])}>{t("folder.new.and")}</Button>
                  <Button variant="quiet" className="py-px" disabled={lines.length >= MOST_LINES} onClick={() => setLines((list) => [...list, line("subject", true)])}>{t("folder.new.addUnless")}</Button>
                </div>
              </>
            ) : (
              <Textarea aria-label={t("folder.new.describeLabel")} placeholder={t("folder.new.describePlaceholder")} value={description} maxLength={500} autoFocus onChange={(event) => setDescription(event.target.value)} className="h-thumb resize-none" />
            )}
          </div>
        ) },
        { name: t("folder.new.inside"), disabled: !mailReady, content: <div ref={placeList} role="radiogroup" aria-label={t("folder.new.inside")} className="flex flex-col">{placeRows(false)}{placeRows(true)}</div> },
        { name: t("folder.new.step.name"), disabled: !mailReady, content: (
          <div className="flex flex-col gap-4">
            {/* The step is already called Name: the field says it once, as its placeholder. */}
            <Field label={t("categories.name")} hideLabel {...(status ? { status } : {})} {...(clash && !taken ? { error: clash } : {})}>
              {({ invalid, ...control }) => <Input invalid={invalid} ok={status?.tone === "ok"} placeholder={t("folder.new.namePlaceholder")} value={name} maxLength={64} onChange={(event) => setName(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && ready && !writing.isPending) submit(); }} {...control} />}
            </Field>
            <Switch label={t("categories.priority")} checked={priority} onChange={setPriority} />
            {failed ? <p role="alert" className="text-sm text-status-danger">{failed}</p> : null}
          </div>
        ) },
      ]} footer={(
        <>
          <span className={`min-w-0 flex-1 ${showMove ? "" : "invisible"}`}>
            {chosen === "exact" ? <Checkbox label={t("folder.new.moveNow", { count: moving.toLocaleString() })} checked={existing} onChange={setExisting} /> : <Checkbox label={t("folder.new.sortExisting")} checked={sortOld} onChange={setSortOld} />}
          </span>
          {step > 0 ? <Button variant="quiet" onClick={() => setStep(step - 1)}>{t("steps.back")}</Button> : null}
          {step < 2 ? <Button variant="primary" disabled={!mailReady} onClick={() => setStep(step + 1)}>{t("steps.next")}</Button> : <Button variant="primary" loading={writing.isPending} disabled={!ready} onClick={submit}>{t("folder.new.create")}</Button>}
        </>
      )} />
    );
  }
  return (
    <Dialog shape="anchored" title={t(category ? "folder.edit.title" : "folder.new.title")} open={open} onOpenChange={onOpenChange}>
      <form className="flex flex-col gap-5" onSubmit={(event) => { event.preventDefault(); if (ready && !writing.isPending) submit(); }}>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t("categories.name")} {...(status ? { status } : {})} {...(clash && !taken ? { error: clash } : {})}>
            {({ invalid, ...control }) => <Input invalid={invalid} ok={status?.tone === "ok"} value={name} maxLength={64} onChange={(event) => setName(event.target.value)} {...control} />}
          </Field>
          <Field label={t("folder.new.inside")}>
            {({ id, ...control }) => <Select id={id} {...(control["aria-describedby"] ? { describedBy: control["aria-describedby"] } : {})} value={place} options={places(all, lead, category?.name)} onChange={setPlace} />}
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
          {senders ? <p className="text-sm text-ink-muted">{tn("folder.edit.alsoSenders", senders)} <Link href={SENDERS_HREF} onClick={() => onOpenChange(false)} className="focus-ring rounded-sm text-accent-default hover:underline">{t("folder.edit.inSenders")}</Link></p> : null}
        </div>
        {chosen === "exact" ? (
          <div className="rounded-md bg-surface-sunken">
            <div className="flex items-center justify-between gap-3 px-4 py-3">
              <span role="status" className="text-md tabular-nums text-ink-secondary">
                {!rule ? t("folder.new.count.waiting") : !counts ? t("folder.new.count.counting") : !counts.conversations ? t("folder.new.noMatch") : (
                  <>
                    <b className="font-medium text-ink-primary">{counts.conversations.toLocaleString()}</b>{` ${t("folder.new.match", { count: "" }).trim()}`}
                    {/* Until the folder has a name there's nowhere to move to, so only what matches counts. */}
                    {named ? <>{" · "}<b className="font-medium text-ink-primary">{(counts.to_move ?? 0).toLocaleString()}</b>{` ${t("folder.new.toMove", { count: "" }).trim()}`}</> : null}
                    {kept && counts.named ? <>{" · "}<b className="font-medium text-ink-primary">{counts.named.toLocaleString()}</b>{` ${t("folder.new.mentionYou", { count: "" }).trim()}`}</> : null}
                  </>
                )}
              </span>
              {counts?.conversations ? <Button variant="quiet" className="py-px underline" aria-expanded={viewing} onClick={() => setViewing(!viewing)}>{t(viewing ? "folder.new.hide" : "folder.new.view")}</Button> : null}
            </div>
            {/* The list opens here, at one height for every tab, and scrolls inside. */}
            <Reveal open={viewing && Boolean(counts?.conversations)}>
              <div className="border-t border-line-subtle px-4 pb-2 pt-3">
                {!named ? <Caught items={matches.data?.here ?? []} /> : <Tabs label={t("folder.new.viewTitle")} tabs={[
                  { value: "move", label: t("folder.new.tab.toMove"), content: <Caught items={matches.data?.to_move ?? []} /> },
                  { value: "here", label: t("folder.new.tab.here"), content: <Caught items={matches.data?.here ?? []} /> },
                  ...(kept ? [{ value: "named", label: t("folder.new.tab.named"), content: <Caught items={matches.data?.named ?? []} /> }] : []),
                ]} />}
              </div>
            </Reveal>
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
          <Button type="submit" variant="primary" loading={writing.isPending} disabled={!ready}>{t(category ? "settings.save" : "folder.new.create")}</Button>
        </div>
      </form>
    </Dialog>
  );
}

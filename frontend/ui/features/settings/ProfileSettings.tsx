"use client";

import { useRef, useState, type ReactNode } from "react";
import type { MailMe, Profile } from "@/ui/client/contracts.generated";
import { useLeadName } from "@/ui/client/home";
import { useMe, useNamedYou, useSaveMe } from "@/ui/client/mail";
import { useProfile, useSaveProfile } from "@/ui/client/onboarding";
import { Avatar } from "@/ui/primitives/Avatar";
import { Button } from "@/ui/primitives/Button";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input, Textarea } from "@/ui/primitives/Input";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { Segmented } from "@/ui/primitives/Segmented";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { TextLink } from "@/ui/primitives/TextLink";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import { NotAboutMe } from "@/ui/features/mail/NotAboutMe";
import { useOpenSource } from "@/ui/features/sources/context";
import { fullHref, mailSource } from "@/ui/features/sources/kinds";

type MePart = "names" | "addresses" | "ids" | "not_you";
type Tone = NonNullable<Profile["tone"]>;
const TONES = ["friendly", "formal", "brief"] as const satisfies readonly Tone[];
const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();
const lines = (text: string | null | undefined) => (text ?? "").split("\n").map((line) => line.trim()).filter(Boolean);

/** A list that saves as it changes: each item removable, one box to add. */
function ListEditor({ items, onChange, placeholder, testId, hint, autoFocus = false }: { items: readonly string[]; onChange: (next: string[]) => void; placeholder: string; testId: string; hint?: string; autoFocus?: boolean }) {
  const [adding, setAdding] = useState("");
  // Kept here while the editor is open, so quick adds build on each other instead of on the last saved list.
  const [list, setList] = useState<string[]>([...items]);
  const change = (next: string[]) => {
    setList(next);
    onChange(next);
  };
  const add = () => {
    const value = adding.trim();
    if (!value || list.some((item) => same(item, value))) return setAdding("");
    change([...list, value]);
    setAdding("");
  };
  return (
    <div data-testid={testId} className="flex flex-col gap-2">
      {list.length ? (
        <ul className="flex flex-col">
          {list.map((item) => (
            <li key={item} className="flex items-center justify-between gap-2 py-1 text-md text-ink-primary">
              <span className="min-w-0 truncate">{item}</span>
              <IconButton icon="close" label={t("me.remove", { item })} onClick={() => change(list.filter((other) => other !== item))} />
            </li>
          ))}
        </ul>
      ) : null}
      <form className="flex items-center gap-2" onSubmit={(event) => { event.preventDefault(); add(); }}>
        <Input autoFocus={autoFocus} aria-label={placeholder} placeholder={placeholder} value={adding} onChange={(event) => setAdding(event.target.value)} />
        <Button type="submit" variant="quiet" disabled={!adding.trim()}>{t("me.add")}</Button>
      </form>
      {hint ? <p className="text-sm text-ink-muted">{hint}</p> : null}
    </div>
  );
}

/** One line of the profile: label, value, and Edit only while hovered. The whole row opens its editor. */
function Row({ label, value, editor, onClose, testId }: { label: string; value: ReactNode; editor: ReactNode; onClose?: () => void; testId: string }) {
  return (
    <Popover
      label={label}
      align="end"
      onOpenChange={(open) => { if (!open) onClose?.(); }}
      trigger={
        <Pressable data-testid={testId} className="group -mx-3 grid w-full grid-cols-profile items-baseline gap-5 rounded-md px-3 py-3 text-left transition-colors duration-fast hover:bg-hover">
          <span className="text-md text-ink-muted">{label}</span>
          <span className="min-w-0 text-md text-ink-primary">{value}</span>
          <span className="text-sm text-ink-primary opacity-0 transition-opacity duration-fast group-hover:opacity-100 group-focus-visible:opacity-100">{t("profile.edit")}</span>
        </Pressable>
      }
    >
      <div className="flex flex-col gap-3">
        <p className="text-sm font-medium text-ink-primary">{label}</p>
        {editor}
      </div>
    </Popover>
  );
}

/** A text the person writes, saved when its editor closes. */
function TextRow({ label, value, shown, multiline = false, placeholder, onSave, testId }: { label: string; value: string; shown?: ReactNode; multiline?: boolean; placeholder?: string; onSave: (next: string) => void; testId: string }) {
  const [draft, setDraft] = useState(value);
  const control = { "aria-label": label, placeholder, value: draft, autoFocus: true };
  return (
    <Row
      testId={testId}
      label={label}
      value={value ? (shown ?? value) : <span className="text-ink-muted">{t("profile.notSet")}</span>}
      onClose={() => { if (draft.trim() !== value.trim()) onSave(draft.trim()); }}
      editor={multiline ? <Textarea rows={4} {...control} onChange={(event) => setDraft(event.target.value)} /> : <Input {...control} onChange={(event) => setDraft(event.target.value)} />}
    />
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col">
      <h2 className="mb-2 text-lg font-medium text-ink-primary">{title}</h2>
      {children}
    </section>
  );
}

/** The business card: who Posty thinks you are, at a glance. The whole card opens its editor. */
function IdentityCard({ profile, me, saveProfile, saveMe }: { profile: Profile; me: MailMe; saveProfile: (changes: Partial<Profile>) => void; saveMe: (part: MePart, next: string[]) => void }) {
  const name = profile.name || me.names?.[0] || "";
  const [draft, setDraft] = useState({ name: profile.name ?? "", role: profile.role ?? "" });
  const close = () => { if (draft.name.trim() !== (profile.name ?? "") || draft.role.trim() !== (profile.role ?? "")) saveProfile({ name: draft.name.trim(), role: draft.role.trim() }); };
  const contact = [...(me.addresses ?? []), ...(me.ids ?? []).map((id) => `@${id}`)];
  return (
    <Popover
      label={t("profile.card")}
      align="end"
      onOpenChange={(open) => { if (!open) close(); }}
      trigger={
        <Pressable data-testid="profile-card" className="group flex w-full flex-col justify-between gap-7 rounded-lg bg-surface-raised p-6 text-left shadow-raised">
          <span className="flex items-start justify-between gap-4">
            <span className="flex min-w-0 flex-col gap-1">
              <span className="font-serif text-title text-ink-primary">{name || t("profile.notSet")}</span>
              {profile.role ? <span className="text-lg text-ink-muted">{profile.role}</span> : null}
            </span>
            {name ? <Avatar name={name} size="lg" /> : null}
          </span>
          <span className="flex items-end justify-between gap-4">
            <span className="flex min-w-0 flex-wrap gap-x-5 gap-y-1 text-sm text-ink-secondary">{contact.map((item) => <span key={item}>{item}</span>)}</span>
            <span className="text-sm text-ink-primary opacity-0 transition-opacity duration-fast group-hover:opacity-100 group-focus-visible:opacity-100">{t("profile.edit")}</span>
          </span>
        </Pressable>
      }
    >
      <div className="flex flex-col gap-4">
        <label className="flex flex-col gap-1 text-sm text-ink-muted">{t("profile.name")}<Input autoFocus autoComplete="name" value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} /></label>
        <label className="flex flex-col gap-1 text-sm text-ink-muted">{t("profile.role")}<Input autoComplete="organization-title" value={draft.role} onChange={(event) => setDraft({ ...draft, role: event.target.value })} /></label>
        <div className="flex flex-col gap-1"><p className="text-sm text-ink-muted">{t("me.addresses")}</p><ListEditor testId="me-addresses" items={me.addresses ?? []} placeholder={t("me.addPlaceholder.addresses")} onChange={(next) => saveMe("addresses", next)} /></div>
        <div className="flex flex-col gap-1"><p className="text-sm text-ink-muted">{t("me.ids")}</p><ListEditor testId="me-ids" items={me.ids ?? []} placeholder={t("me.addPlaceholder.ids")} hint={t("me.ids.hint", { id: me.ids?.[0] ?? "" })} onChange={(next) => saveMe("ids", next)} /></div>
      </div>
    </Popover>
  );
}

export function ProfileSettings() {
  const profileQuery = useProfile();
  const meQuery = useMe();
  const saveProfileMutation = useSaveProfile();
  const saveMeMutation = useSaveMe();
  const toast = useToast();
  const agent = useLeadName();
  // Each save builds on the one before it, even before the first comes back, so quick edits never drop each other.
  const latest = useRef<{ profile?: Profile; me?: MailMe; seenProfile?: Profile; seenMe?: MailMe }>({});
  if (profileQuery.data && profileQuery.data !== latest.current.seenProfile) latest.current = { ...latest.current, profile: profileQuery.data, seenProfile: profileQuery.data };
  if (meQuery.data && meQuery.data !== latest.current.seenMe) latest.current = { ...latest.current, me: meQuery.data, seenMe: meQuery.data };
  if (profileQuery.isError || meQuery.isError) return <ErrorState title={t("profile.error")} onRetry={() => { void profileQuery.refetch(); void meQuery.refetch(); }} />;
  const profile = profileQuery.data;
  const me = meQuery.data;
  if (!profile || !me) return <Skeleton className="h-6 w-full" />;
  const failed = () => toast({ title: t("profile.saveError"), tone: "danger" });
  const saveProfile = (changes: Partial<Profile>) => {
    const next = { ...(latest.current.profile ?? profile), ...changes };
    latest.current.profile = next;
    saveProfileMutation.mutate(next, { onError: failed });
  };
  const saveMe = (part: MePart, list: string[]) => {
    const next = { ...(latest.current.me ?? me), [part]: list };
    latest.current.me = next;
    saveMeMutation.mutate(next, { onError: failed });
  };
  // The card already says the full name; "Also called" lists the rest, and saving keeps the full name.
  const names = me.names ?? [];
  const fullName = profile.name ? names.filter((item) => same(item, profile.name ?? "")) : [];
  const otherNames = names.filter((item) => !fullName.includes(item));
  const people = lines(profile.vips);
  const tone = (profile.tone ?? "friendly") as Tone;
  return (
    <div data-testid="profile" className="flex flex-col gap-7">
      <div className="flex flex-col gap-3">
        <IdentityCard key={`${profile.name}|${profile.role}`} profile={profile} me={me} saveProfile={saveProfile} saveMe={saveMe} />
        <p className="px-1 text-sm text-ink-muted">{t("profile.caption", { agent })}</p>
      </div>

      <Group title={t("profile.group.writing")}>
        <div className="grid grid-cols-profile items-baseline gap-5 py-3">
          <span className="text-md text-ink-muted">{t("profile.tone")}</span>
          <div className="col-span-2 flex flex-col items-start gap-2">
            <Segmented label={t("profile.tone")} hideLabel value={tone} options={TONES.map((value) => ({ value, label: t(`profile.tone.${value}`) }))} onChange={(next) => saveProfile({ tone: next })} />
            <p className="font-serif text-lg text-ink-muted">{t(`profile.tone.sample.${tone}`)}</p>
          </div>
        </div>
        <TextRow key={`sig-${profile.signature}`} testId="profile-signature" label={t("profile.signature")} value={profile.signature ?? ""} multiline shown={<span className="whitespace-pre-line font-serif text-lg">{profile.signature}</span>} onSave={(signature) => saveProfile({ signature })} />
      </Group>

      <Group title={t("profile.group.means")}>
        <Row testId="profile-names" label={t("profile.alsoCalled")} value={otherNames.length ? otherNames.join(", ") : <span className="text-ink-muted">{t("profile.notSet")}</span>} editor={<ListEditor autoFocus testId="me-names" items={otherNames} placeholder={t("me.addPlaceholder.names")} onChange={(next) => saveMe("names", [...fullName, ...next])} />} />
        <Row testId="profile-not-you" label={t("me.notYou")} value={me.not_you?.length ? me.not_you.join(", ") : <span className="text-ink-muted">{t("profile.notSet")}</span>} editor={<ListEditor autoFocus testId="me-not_you" items={me.not_you ?? []} placeholder={t("me.addPlaceholder.not_you")} hint={t("me.notYou.hint")} onChange={(next) => saveMe("not_you", next)} />} />
      </Group>

      <Group title={t("profile.group.matters")}>
        <Row
          testId="profile-vips"
          label={t("profile.vips")}
          value={people.length ? <span className="flex flex-wrap gap-x-5 gap-y-2">{people.map((person) => <span key={person} className="inline-flex items-center gap-2"><Avatar name={person} size="md" />{person}</span>)}</span> : <span className="text-ink-muted">{t("profile.notSet")}</span>}
          editor={<ListEditor autoFocus testId="profile-vips-list" items={people} placeholder={t("profile.vips.add")} hint={t("profile.vips.hint")} onChange={(next) => saveProfile({ vips: next.join("\n") })} />}
        />
        <TextRow key={`about-${profile.about}`} testId="profile-about" label={t("profile.about")} value={profile.about ?? ""} multiline placeholder={t("profile.about.hint")} onSave={(about) => saveProfile({ about })} />
      </Group>
    </div>
  );
}

/** What naming the person let through lately, each with the words that did it, and a way to say no. */
export function NamedLately() {
  const named = useNamedYou();
  const openSource = useOpenSource();
  const items = named.data?.items ?? [];
  return (
    <Group title={t("me.named.title")}>
      {named.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {named.data && !items.length ? <p className="py-3 text-md text-ink-muted">{t("me.named.empty")}</p> : null}
      <ul className="flex flex-col">
        {items.map((item) => (
          <li key={item.thread} data-testid="named-you" className="flex flex-col gap-1 py-3">
            <div className="flex justify-between gap-3 text-sm text-ink-muted">
              <span>{t("me.named.in", { sender: item.sender, folder: item.folder ?? "" })}</span>
              <span>{new Date(item.date).toLocaleDateString(undefined, { day: "numeric", month: "short" })}</span>
            </div>
            <q className="text-md text-ink-primary">{item.quote}</q>
            <div className="flex justify-between gap-3 text-sm">
              <TextLink
                href={fullHref(mailSource(item.thread))}
                onClick={(event) => {
                  event.preventDefault();
                  openSource.open({ ...mailSource(item.thread), title: item.subject });
                }}
                className="min-w-0 truncate text-ink-muted"
              >
                {item.subject}
              </TextLink>
              <NotAboutMe thread={item.thread} quote={item.quote} />
            </div>
          </li>
        ))}
      </ul>
    </Group>
  );
}

"use client";

import { useState } from "react";
import { Checkbox } from "@/ui/primitives/Checkbox";
import type { SaveTrigger, Trigger } from "@/ui/client/contracts.generated";
import { useSaveRoutine, useSaveTrigger, useTriggers } from "@/ui/client/work";
import { Button } from "@/ui/primitives/Button";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Field } from "@/ui/primitives/Field";
import { Input, Textarea } from "@/ui/primitives/Input";
import { Select } from "@/ui/primitives/Select";
import { SessionLink } from "@/ui/features/assistant/SessionLink";
import { MoreOptions, runOptions, savedRunOptions } from "./RunOptions";
import { RoutineFrame, type InPlace } from "./routines/RoutineFrame";
import { useExtras } from "./routines/useExtras";
import { t } from "@/ui/strings";

type Event = NonNullable<SaveTrigger["event"]>;

export const triggerSaved = (trigger: Trigger, enabled = trigger.enabled ?? true): SaveTrigger => ({
  id: trigger.id,
  title: trigger.title,
  ...(trigger.kind === "mail" ? {} : { event: trigger.event as Event }),
  prompt: trigger.prompt ?? "",
  enabled,
  token_limit: trigger.token_limit ?? 0,
  context_mode: trigger.context_mode ?? null,
  keep_messages: trigger.keep_messages ?? null,
  // Which mail it's for goes back with every save, so switching it off and on keeps it.
  match_from: trigger.match_from ?? "",
  match_subject: trigger.match_subject ?? "",
  match_words: trigger.match_words ?? "",
  match_me: trigger.match_me ?? false,
});

/** What starts an agent when something happens, as a schedule does when a time comes. */
export function TriggerForm({ initial, inPlace, onSaved }: { initial?: Trigger; inPlace?: InPlace; onSaved: () => void }) {
  const triggers = useTriggers();
  const save = useSaveTrigger();
  const change = useSaveRoutine();
  const extras = useExtras(inPlace?.detail);
  const builtIn = initial?.kind === "mail";
  const events = triggers.data?.events ?? [];
  const [title, setTitle] = useState(initial?.title ?? "");
  const [event, setEvent] = useState<string>(initial?.event ?? events[0]?.event ?? "mail.urgent");
  const [prompt, setPrompt] = useState(initial?.prompt ?? "");
  const [options, setOptions] = useState(runOptions(initial));
  const [from, setFrom] = useState(initial?.match_from ?? "");
  const [subject, setSubject] = useState(initial?.match_subject ?? "");
  const [words, setWords] = useState(initial?.match_words ?? "");
  const [aboutMe, setAboutMe] = useState(initial?.match_me ?? false);
  const detail = inPlace?.detail;
  const values: SaveTrigger = {
    ...(initial ? { id: initial.id, enabled: initial.enabled ?? true } : {}),
    title: title.trim(),
    ...(builtIn ? {} : { event: event as Event }),
    prompt,
    ...(builtIn ? {} : { match_from: from.trim(), match_subject: subject.trim(), match_words: words.trim(), match_me: aboutMe }),
    ...savedRunOptions(options),
  };
  const submit = () => (detail ? change.mutate({ id: detail.routine.id, trigger: values, ...extras.values }, { onSuccess: onSaved }) : save.mutate(values, { onSuccess: onSaved }));
  const more = <MoreOptions values={options} onChange={setOptions} />;
  if (builtIn) {
    return (
      <form className="flex flex-col gap-4" onSubmit={(submitted) => { submitted.preventDefault(); submit(); }}>
        {initial?.session ? <div><SessionLink className="text-sm" session={initial.session}>{t("triggers.chat")}</SessionLink></div> : null}
        {more}
        {save.isError ? <ErrorState title={t("triggers.saveFailed")} /> : null}
        <div><Button type="submit" variant="primary" loading={save.isPending}>{t("settings.save")}</Button></div>
      </form>
    );
  }
  const matches = (
    <>
      <Field label={t("triggers.match.from")} {...(detail ? {} : { hint: t("triggers.match.from.hint") })}>{({ invalid, ...control }) => <Input invalid={invalid} value={from} onChange={(change) => setFrom(change.target.value)} {...control} />}</Field>
      <Field label={t("triggers.match.subject")} {...(detail ? {} : { hint: t("triggers.match.subject.hint") })}>{({ invalid, ...control }) => <Input invalid={invalid} value={subject} onChange={(change) => setSubject(change.target.value)} {...control} />}</Field>
      <Field label={t("triggers.match.words")} {...(detail ? {} : { hint: t("triggers.match.words.hint") })}>{({ invalid, ...control }) => <Input invalid={invalid} value={words} onChange={(change) => setWords(change.target.value)} {...control} />}</Field>
      <Checkbox label={t("triggers.match.me")} checked={aboutMe} onChange={setAboutMe} />
    </>
  );
  return (
    <RoutineFrame
      inPlace={inPlace}
      name={title}
      nameLabel={t("triggers.name")}
      onName={setTitle}
      ready={Boolean(title.trim()) && (Boolean(prompt.trim()) || Boolean(detail?.routine.skills.length))}
      pending={save.isPending || change.isPending}
      error={save.error ?? change.error}
      submit={t(initial ? "settings.save" : "triggers.add")}
      onSubmit={submit}
    >
      <Field label={t(detail ? "routine.starts" : "triggers.event")}>{({ invalid, id }) => <Select id={id} label={t("triggers.event")} invalid={invalid} value={event} options={events.map((row) => ({ value: row.event, label: row.label }))} onChange={setEvent} />}</Field>
      {detail ? matches : (
        <fieldset className="flex flex-col gap-3">
          <legend className="mb-2 text-sm font-medium text-ink-muted">{t("triggers.match.title")}</legend>
          {matches}
        </fieldset>
      )}
      <Field label={t(detail ? "routine.does" : "triggers.prompt")} {...(detail ? {} : { hint: t("triggers.prompt.hint") })}>{({ invalid, ...control }) => <Textarea invalid={invalid} rows={3} className="grow-field" value={prompt} onChange={(change) => setPrompt(change.target.value)} {...control} />}</Field>
      {extras.fields}
      {more}
    </RoutineFrame>
  );
}

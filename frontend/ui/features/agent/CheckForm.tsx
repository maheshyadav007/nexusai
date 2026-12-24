"use client";

import { useState } from "react";
import type { RoutineCheck, SaveCheck } from "@/ui/client/contracts.generated";
import { useSaveCheck, useSaveRoutine } from "@/ui/client/work";
import { Field } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";
import { t } from "@/ui/strings";
import { RoutineFrame, type InPlace } from "./routines/RoutineFrame";

const DEFAULT_MINUTES = 60;
const DEFAULT_STATUS = 200;
const FEWEST_MINUTES = 5;
const MOST_MINUTES = 1440;

/** A routine that starts on a check: a web address looked at every so often, with no AI. It tells
 * you once when it goes down and once when it's back. */
export function CheckForm({ initial, inPlace, onSaved }: { initial?: RoutineCheck; inPlace?: InPlace; onSaved: () => void }) {
  const save = useSaveCheck();
  const change = useSaveRoutine();
  const [title, setTitle] = useState(initial?.title ?? "");
  const [url, setUrl] = useState(initial?.url ?? "");
  const [minutes, setMinutes] = useState(String(initial?.every_minutes ?? DEFAULT_MINUTES));
  const [status, setStatus] = useState(String(initial?.expect_status ?? DEFAULT_STATUS));
  const every = Number(minutes);
  const ready = Boolean(title.trim() && url.trim()) && every >= FEWEST_MINUTES && every <= MOST_MINUTES;
  const detail = inPlace?.detail;
  const values: SaveCheck = { ...(initial ? { id: initial.id, enabled: initial.enabled ?? true } : {}), title: title.trim(), url: url.trim(), every_minutes: every, expect_status: Number(status) || DEFAULT_STATUS };
  return (
    <RoutineFrame
      inPlace={inPlace}
      name={title}
      nameLabel={t("checks.name")}
      onName={setTitle}
      ready={ready}
      pending={save.isPending || change.isPending}
      error={save.error ?? change.error}
      submit={t(initial ? "checks.save" : "checks.create")}
      onSubmit={() => (detail ? change.mutate({ id: detail.routine.id, check: values }, { onSuccess: onSaved }) : save.mutate(values, { onSuccess: onSaved }))}
    >
      {detail ? null : <p className="text-md text-ink-secondary">{t("checks.about")}</p>}
      <Field label={t("checks.url")} hint={t("checks.url.hint")}>{({ invalid, ...control }) => <Input invalid={invalid} type="url" value={url} onChange={(change) => setUrl(change.target.value)} {...control} />}</Field>
      <Field label={t("checks.every")} hint={t("checks.every.hint")}>{({ invalid, ...control }) => <Input invalid={invalid} type="number" min={FEWEST_MINUTES} max={MOST_MINUTES} value={minutes} onChange={(change) => setMinutes(change.target.value)} {...control} />}</Field>
      <Field label={t("checks.expect")} hint={t("checks.expect.hint")}>{({ invalid, ...control }) => <Input invalid={invalid} type="number" min={100} max={599} value={status} onChange={(change) => setStatus(change.target.value)} {...control} />}</Field>
    </RoutineFrame>
  );
}

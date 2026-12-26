"use client";

import { type FormEvent, type ReactNode } from "react";
import type { RoutineDetail } from "@/ui/client/contracts.generated";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { Field, FieldRows } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";
import { PageBar, PageBody } from "@/ui/primitives/Page";
import { BareTextarea } from "@/ui/primitives/Pressable";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";

/** Editing on the routine's own page: its rows turn into fields where they stand. */
export interface InPlace {
  detail?: RoutineDetail;
  onCancel: () => void;
  /** What stays under the fields while they're edited. */
  below?: ReactNode;
}

export function BackToRoutines() {
  return (
    <TextLink href="/agent/schedules" className="inline-flex items-center gap-2 text-md text-ink-secondary no-underline hover:text-ink-primary">
      <Icon name="chevronLeft" className="h-4 w-4" />
      {t("routine.back")}
    </TextLink>
  );
}

export function RoutineColumn({ children }: { children: ReactNode }) {
  return <PageBody><div className="mx-auto flex w-full max-w-reading flex-col gap-6 px-5 pb-7 pt-6">{children}</div></PageBody>;
}

/** The name, the fields and the buttons of a routine's form: a stack in the New panel, or in place
 *  on its page, under the same header. */
export function RoutineFrame({ inPlace, name, nameLabel, onName, ready, pending, error, submit, onSubmit, remove, children }: { inPlace?: InPlace | undefined; name: string; nameLabel?: string; onName?: (name: string) => void; ready: boolean; pending: boolean; error?: Error | null; submit: string; onSubmit: () => void; remove?: ReactNode; children: ReactNode }) {
  const submitted = (event: FormEvent) => {
    event.preventDefault();
    if (ready && !pending) onSubmit();
  };
  const problem = error ? <p role="alert" className="text-md text-status-danger">{error.message}</p> : null;
  if (inPlace) {
    return (
      <form data-testid="routine-edit" className="page-frame" onSubmit={submitted}>
        <PageBar
          title={<BackToRoutines />}
          end={
            <>
              <Button variant="quiet" onClick={inPlace.onCancel}>{t("routine.cancel")}</Button>
              <Button type="submit" variant="primary" loading={pending} disabled={!ready}>{t("settings.save")}</Button>
            </>
          }
        />
        <RoutineColumn>
          {/* The name keeps its size and place; only its border says it can be typed in. One that
              comes with the app has a name of its own, which stays. */}
          {onName ? <h1 className="sr-only">{name}</h1> : null}
          {onName ? <BareTextarea autoFocus rows={1} aria-label={nameLabel} value={name} maxLength={1000} onChange={(event) => onName(event.target.value.replace(/\n/g, " "))} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }} className="focus-ring -mx-3 rounded-md border border-line-strong px-3 py-2 font-serif text-title" /> : <h1 className="font-serif text-title py-2 text-ink-primary">{name}</h1>}
          {problem}
          <FieldRows>{children}</FieldRows>
          {inPlace.below}
        </RoutineColumn>
      </form>
    );
  }
  return (
    <form className="flex flex-col gap-4" onSubmit={submitted}>
      {onName ? <Field label={nameLabel ?? ""}>{({ invalid, ...control }) => <Input invalid={invalid} value={name} maxLength={200} onChange={(event) => onName(event.target.value)} {...control} />}</Field> : null}
      {children}
      {problem}
      <div className="flex items-center justify-between gap-3">
        <Button type="submit" variant="primary" loading={pending} disabled={!ready}>{submit}</Button>
        {remove}
      </div>
    </form>
  );
}

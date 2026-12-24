"use client";

import { createContext, useContext, useId, type ReactNode } from "react";

export interface FieldControlProps {
  id: string;
  "aria-describedby"?: string;
  invalid: boolean;
}

/** A word about the field that has nowhere else to go ("Available", "Exists"), set on the
 *  control's top border so nothing below it moves. */
export interface FieldStatus {
  label: string;
  tone: "ok" | "danger";
}

const STATUS_TONE = { ok: "text-status-success", danger: "text-status-danger" } as const;

const Rows = createContext(false);

/** Fields as rows, each name in a column beside its control, for a page whose facts turn into
 *  fields where they stand (a routine's). */
/** Whether fields stand beside their names here, so what isn't a field can line up with them. */
export const useFieldRows = () => useContext(Rows);

export function FieldRows({ children }: { children: ReactNode }) {
  return <Rows.Provider value><div className="flex flex-col gap-3">{children}</div></Rows.Provider>;
}

export function Field({ label, hideLabel = false, hint, error, status, aside, children }: { label: string; hideLabel?: boolean; hint?: string; error?: string; status?: FieldStatus; aside?: ReactNode; children: (control: FieldControlProps) => ReactNode }) {
  const id = useId();
  const noteId = `${id}-note`;
  const statusId = `${id}-status`;
  const rows = useContext(Rows);
  const note = error ?? hint;
  const described = [note ? noteId : "", status ? statusId : ""].filter(Boolean).join(" ");
  const noted = note ? (
    <p id={noteId} role={error ? "alert" : undefined} className={`text-sm ${error ? "text-status-danger" : "text-ink-muted"}`}>
      {note}
    </p>
  ) : null;
  if (rows) {
    return (
      <div data-field className="flex flex-wrap gap-x-3 gap-y-1">
        <label htmlFor={id} className="flex min-h-control w-day shrink-0 items-center self-start text-md text-ink-muted">{label}</label>
        <div className="flex min-w-field flex-1 flex-col gap-1">
          {children({ id, invalid: Boolean(error), ...(described ? { "aria-describedby": described } : {}) })}
          {noted}
        </div>
      </div>
    );
  }
  return (
    <div data-field className="flex flex-col gap-1">
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={id} className={hideLabel ? "sr-only" : "text-md font-medium text-ink-primary"}>
          {label}
        </label>
        {aside}
      </div>
      <div className="relative">
        {children({ id, invalid: Boolean(error) || status?.tone === "danger", ...(described ? { "aria-describedby": described } : {}) })}
        {status ? (
          <span id={statusId} role="status" className={`pointer-events-none absolute -top-2 right-3 bg-surface-raised px-1 text-sm leading-none ${STATUS_TONE[status.tone]}`}>
            {status.label}
          </span>
        ) : null}
      </div>
      {noted}
    </div>
  );
}

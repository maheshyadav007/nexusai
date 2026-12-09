"use client";

import { useState, type KeyboardEvent } from "react";
import { Icon } from "@/ui/icons";
import { t } from "@/ui/strings";
import { BareInput, Pressable } from "./Pressable";

/** Several values in one field, each a chip; any one of them counts. Enter, a comma or leaving
 *  the field adds what's typed; Backspace in an empty field takes the last chip back to edit. */
export function ChipInput({ label, values, onChange, placeholder, more, autoFocus = false }: { label: string; values: readonly string[]; onChange: (values: string[]) => void; placeholder: string; more: string; autoFocus?: boolean }) {
  const [draft, setDraft] = useState("");
  const add = (text: string) => {
    const clean = text.trim();
    setDraft("");
    if (clean && !values.some((value) => value.toLocaleLowerCase() === clean.toLocaleLowerCase())) onChange([...values, clean]);
  };
  const keys = (event: KeyboardEvent<HTMLInputElement>) => {
    if ((event.key === "Enter" || event.key === ",") && draft.trim()) {
      event.preventDefault();
      add(draft);
    } else if (event.key === "Backspace" && !draft && values.length) {
      event.preventDefault();
      setDraft(values[values.length - 1] ?? "");
      onChange(values.slice(0, -1));
    }
  };
  return (
    <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1 px-2 py-1">
      {values.map((value) => (
        <span key={value} className="flex items-center gap-1 rounded-sm bg-surface-sunken py-px pl-2 pr-1 text-md text-ink-primary">
          {value}
          <Pressable aria-label={t("chips.remove", { value })} onClick={() => onChange(values.filter((item) => item !== value))} className="rounded-sm text-ink-muted hover:text-ink-primary">
            <Icon name="close" />
          </Pressable>
        </span>
      ))}
      <BareInput aria-label={label} autoFocus={autoFocus} value={draft} maxLength={500} placeholder={values.length ? more : placeholder} onChange={(event) => setDraft(event.target.value.replace(",", ""))} onKeyDown={keys} onBlur={() => add(draft)} className="min-w-0 flex-1 py-1 text-md outline-none" />
    </div>
  );
}

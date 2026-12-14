"use client";

import { useState } from "react";
import { Icon } from "@/ui/icons";
import { t } from "@/ui/strings";
import type { InputHTMLAttributes, Ref, TextareaHTMLAttributes } from "react";

const fieldClass = (invalid: boolean, ok = false) =>
  `focus-ring w-full rounded-md border bg-surface-raised px-3 text-md text-ink-primary transition-colors duration-fast placeholder:text-ink-muted disabled:cursor-not-allowed disabled:bg-surface-sunken disabled:text-ink-muted ${invalid ? "border-status-danger" : ok ? "border-status-success" : "border-line-strong"}`;

/** A one-line field: the theme's control height, like the buttons and tabs beside it. */
export const controlClass = (invalid: boolean, ok = false) => `${fieldClass(invalid, ok)} h-control`;

/** ok: the value is good to go, shown on the border (a name that's free). */
export function Input({ invalid = false, ok = false, className = "", ...props }: InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean; ok?: boolean; ref?: Ref<HTMLInputElement> }) {
  const [visible, setVisible] = useState(false);
  if (props.type !== "password") return <input aria-invalid={invalid || undefined} className={`${controlClass(invalid, ok)} ${className}`} {...props} />;
  return <span className="relative block w-full">
    <input aria-invalid={invalid || undefined} className={`${controlClass(invalid)} pr-6 ${className}`} {...props} type={visible ? "text" : "password"} />
    <button type="button" aria-label={t(visible ? "password.hide" : "password.show")} aria-pressed={visible} disabled={props.disabled} onClick={() => setVisible(value => !value)} className="focus-ring absolute inset-y-0 right-0 flex w-6 items-center justify-center rounded-md text-ink-muted"><Icon name={visible ? "eyeOff" : "eye"} /></button>
  </span>;
}

export function Textarea({ invalid = false, className = "", ...props }: TextareaHTMLAttributes<HTMLTextAreaElement> & { invalid?: boolean; ref?: Ref<HTMLTextAreaElement> }) {
  return <textarea aria-invalid={invalid || undefined} className={`${fieldClass(invalid)} py-2 ${className}`} {...props} />;
}

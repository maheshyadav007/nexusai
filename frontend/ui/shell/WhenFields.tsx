"use client";

import { useState } from "react";
import { useDateOnly, useTimeOnly } from "@/ui/client/format";
import { Month } from "@/ui/primitives/Month";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { SelectButton } from "@/ui/primitives/Select";
import { TimeInput } from "@/ui/primitives/TimeInput";
import { t } from "@/ui/strings";

const iso = (date: Date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;

interface FieldProps { id?: string; label?: string; value: string; invalid?: boolean; onChange: (value: string) => void }

/** The one way the app asks for a time: "HH:MM", shown as the person's settings write it. */
export function TimeField(props: FieldProps & { describedBy?: string }) {
  const clock = useTimeOnly();
  return <TimeInput {...props} format={(time) => clock(`2000-01-01T${time}`)} />;
}

/** The one way it asks for a day on its own: the same month as in a task's When. `clearable` for a
 *  day that can be left out. */
export function DateField({ id, label, value, min, clearable = false, onChange }: Omit<FieldProps, "invalid" | "label"> & { label: string; min?: string; clearable?: boolean }) {
  const [open, setOpen] = useState(false);
  const day = useDateOnly();
  const pick = (next: string) => { setOpen(false); onChange(next); };
  return (
    <Popover label={label} align="start" open={open} onOpenChange={setOpen} trigger={<SelectButton id={id} label={label}>{value ? day(value) : <span className="text-ink-muted">{t("todo.day.none")}</span>}</SelectButton>}>
      <div className="-m-2 flex flex-col gap-1">
        <Month value={value || null} today={iso(new Date())} {...(min ? { min } : {})} previous={t("todo.month.previous")} next={t("todo.month.next")} onPick={pick} />
        {clearable && value ? <Pressable onClick={() => pick("")} className="flex h-control items-center rounded-md px-2 text-md text-ink-primary transition-colors duration-fast hover:bg-hover">{t("todo.day.none")}</Pressable> : null}
      </div>
    </Popover>
  );
}

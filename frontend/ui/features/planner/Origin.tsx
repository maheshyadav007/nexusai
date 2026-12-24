"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { Reminder, Task } from "@/ui/client/contracts.generated";
import { useLeadName } from "@/ui/client/home";
import { SourceChip } from "@/ui/features/sources/SourceChip";
import { Button } from "@/ui/primitives/Button";
import { Field } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";
import { SourceRef } from "@/ui/primitives/SourceRef";
import { t } from "@/ui/strings";

// Who asked for a task or reminder and where, the same on both pages (NY-11, NY-14).
type Item = Pick<Task | Reminder, "asked_by" | "source_ref" | "room" | "room_name" | "room_message" | "prepared_in">;

function RoomChip({ item }: { item: Item }) {
  const router = useRouter();
  const href = `/messages?room=${item.room}${item.room_message ? `&message=${item.room_message}` : ""}`;
  const open = () => router.push(href);
  return <SourceRef icon="roomGroup" title={item.room_name ?? ""} href={href} look="inline" onOpen={open} onOpenFull={open} />;
}

/** The bits of a row's small line that say who asked, and in which room or email. A company's long
 *  "Name/Title/Team" is cut, so the room or email still shows. */
export const originBits = (item: Item) => [
  item.asked_by ? <span key="who" title={item.asked_by} className="max-w-thumb-wide shrink-0 truncate text-ink-secondary">{item.asked_by}</span> : null,
  item.room && item.room_name ? <RoomChip key="room" item={item} /> : null,
  item.source_ref ? <SourceChip key="source" source={item.source_ref} look="inline" /> : null,
];

/** Who asked, to correct. Saved on leaving the field, like the title. */
export function AskedByField({ value, onSave }: { value: string; onSave: (name: string) => void }) {
  const [name, setName] = useState(value);
  useEffect(() => setName(value), [value]);
  return <Field label={t("tasks.askedBy")}>{({ invalid, ...control }) => <Input invalid={invalid} maxLength={200} value={name} onChange={(event) => setName(event.target.value)} onBlur={() => name.trim() !== value && onSave(name.trim())} {...control} />}</Field>;
}

/** Opens the room's chat at what Posty prepared for this. */
export function PreparedButton({ item }: { item: Item }) {
  const router = useRouter();
  const agent = useLeadName();
  if (!item.prepared_in || !item.room || !item.room_name) return null;
  return <Button variant="quiet" onClick={() => router.push(`/messages?room=${item.room}&turn=${item.prepared_in}`)}>{t("tasks.prepared", { name: agent })}</Button>;
}

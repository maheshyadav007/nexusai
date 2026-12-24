"use client";

import { useState, type ReactNode } from "react";
import { ALL_ROOMS, useRooms } from "@/ui/client/messages";
import { personKey } from "@/ui/client/todos";
import { useReminders, useTasks } from "@/ui/client/work";
import { Icon, type IconName } from "@/ui/icons";
import { Input } from "@/ui/primitives/Input";
import { Popover } from "@/ui/primitives/Popover";
import { RowButton } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";

export interface Who {
  person: string;
  room: { id: number; name: string } | null;
}

export const NOBODY: Who = { person: "", room: null };

export const whoWords = ({ person, room }: Who) => (person && room ? t("todo.in", { who: person, room: room.name }) : person || room?.name || "");

const FEW = 6;

function Option({ icon, label, picked, onPick }: { icon: IconName; label: string; picked: boolean; onPick: () => void }) {
  return <RowButton aria-pressed={picked} onClick={onPick} className={picked ? "bg-selected" : ""}><Icon name={icon} className="h-4 w-4 shrink-0 text-ink-muted" /><span className="min-w-0 truncate text-md text-ink-primary">{label}</span></RowButton>;
}

/** A person, a room, or a person in a room. People are those who asked before or have a chat with
 *  the person; any other name can be typed. Enter picks the first one shown. */
export function WhoPicker({ value, trigger, open, onOpenChange, onChange }: { value: Who; trigger: ReactNode; open: boolean; onOpenChange: (open: boolean) => void; onChange: (who: Who) => void }) {
  const [words, setWords] = useState("");
  const rooms = useRooms(ALL_ROOMS).data?.rooms ?? [];
  const tasks = useTasks(true).data?.tasks ?? [];
  const reminders = useReminders(true).data?.reminders ?? [];
  const typed = words.trim();
  const has = (name: string) => personKey(name).includes(personKey(typed));
  // A chat with one person is that person, not a room.
  const names = [...rooms.filter((room) => room.kind === "direct").map((room) => room.name), ...[...tasks, ...reminders].flatMap((one) => one.asked_by || [])];
  const people = [...new Map(names.map((name) => [personKey(name), name])).values()].sort((a, b) => a.localeCompare(b));
  const foundPeople = people.filter(has).slice(0, FEW);
  const foundRooms = rooms.filter((room) => room.kind !== "direct" && has(room.name)).slice(0, FEW);
  const pick = (who: Who) => { onChange(who); setWords(""); onOpenChange(false); };
  const known = people.some((name) => personKey(name) === personKey(typed));
  const heading = (label: string) => <p className="px-3 pb-1 pt-2 text-sm font-medium text-ink-muted">{label}</p>;
  return (
    <Popover label={t("todo.who")} trigger={trigger} align="start" size="default" open={open} onOpenChange={(next) => { if (!next) setWords(""); onOpenChange(next); }}>
      <div className="-m-2 flex flex-col">
        <Input autoFocus aria-label={t("todo.who.find")} placeholder={t("todo.who.find")} value={words} maxLength={200} onChange={(event) => setWords(event.target.value)} onKeyDown={(event) => {
          if (event.key !== "Enter" || !typed) return;
          event.preventDefault();
          const person = foundPeople[0];
          const room = foundRooms[0];
          pick(person ? { ...value, person } : room ? { ...value, room: { id: room.id, name: room.name } } : { ...value, person: typed });
        }} />
        {foundPeople.length ? heading(t("todo.who.people")) : null}
        {foundPeople.map((person) => <Option key={person} icon="person" label={person} picked={personKey(person) === personKey(value.person)} onPick={() => pick({ ...value, person })} />)}
        {foundRooms.length ? heading(t("todo.who.rooms")) : null}
        {foundRooms.map((room) => <Option key={room.id} icon="roomGroup" label={room.name} picked={room.id === value.room?.id} onPick={() => pick({ ...value, room: { id: room.id, name: room.name } })} />)}
        {typed && !known ? <Option icon="person" label={t("todo.who.use", { name: typed })} picked={false} onPick={() => pick({ ...value, person: typed })} /> : null}
        {value.person || value.room ? <div className="mt-1 border-t border-line-subtle pt-1"><RowButton onClick={() => pick(NOBODY)} className="text-md text-ink-secondary">{t("todo.who.clear")}</RowButton></div> : null}
      </div>
    </Popover>
  );
}

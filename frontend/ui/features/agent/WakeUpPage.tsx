"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import type { RoutineRunRow, WaitFor, WakeUp } from "@/ui/client/contracts.generated";
import { isoDay } from "@/ui/client/clock";
import { startWords, useRelativeTime, useRunTime } from "@/ui/client/format";
import { useRooms } from "@/ui/client/messages";
import { useSaveWakeUp, useWakeUp, useWakeUpAction } from "@/ui/client/sessions";
import { SessionLink } from "@/ui/features/assistant/SessionLink";
import { Checkbox } from "@/ui/primitives/Checkbox";
import { Field } from "@/ui/primitives/Field";
import { Input, Textarea } from "@/ui/primitives/Input";
import { Select } from "@/ui/primitives/Select";
import { DateField, TimeField } from "@/ui/shell/WhenFields";
import { t, type StringKey } from "@/ui/strings";
import { Gone, Loading } from "./RoutinePage";
import { Recent, RunList } from "./routines/Recent";
import { RoutineFrame } from "./routines/RoutineFrame";
import { Fact, RoutineView } from "./routines/RoutineView";
import { useRoutineActions } from "./routines/useRoutineActions";

type On = "time" | WaitFor["on"];
const KINDS: readonly { value: On; label: StringKey }[] = [
  { value: "time", label: "routines.wait.time" },
  { value: "mail", label: "routines.wait.mail" },
  { value: "message", label: "routines.wait.message" },
];
// SaveWakeUp.title.
const TITLE_LENGTH = 60;
const twoDigits = (value: number) => String(value).padStart(2, "0");

/** A wake-up's form: the same as a routine's, for what runs once in its chat. */
function EditWakeUp({ wakeup, onDone }: { wakeup: WakeUp; onDone: () => void }) {
  const save = useSaveWakeUp();
  const rooms = useRooms().data?.rooms ?? [];
  const was = wakeup.waits_for;
  const due = wakeup.due ? new Date(wakeup.due) : null;
  const [title, setTitle] = useState(wakeup.title);
  const [purpose, setPurpose] = useState(wakeup.purpose);
  const [on, setOn] = useState<On>(was?.on ?? "time");
  const [date, setDate] = useState(due ? isoDay(due) : "");
  const [time, setTime] = useState(due ? `${twoDigits(due.getHours())}:${twoDigits(due.getMinutes())}` : "");
  const [sender, setSender] = useState(was?.sender ?? "");
  const [subject, setSubject] = useState(was?.subject ?? "");
  const [words, setWords] = useState(was?.words ?? "");
  const [aboutMe, setAboutMe] = useState(was?.mentions_me ?? false);
  const [room, setRoom] = useState(was?.room != null ? String(was.room) : "");

  // One with both shows its time beside what it waits for, and saving sends both.
  const both = Boolean(due && was);
  const timed = on === "time" || both;
  const sameTime = due !== null && date === isoDay(due) && time === `${twoDigits(due.getHours())}:${twoDigits(due.getMinutes())}`;
  const wait: WaitFor | null = on === "time" ? null
    : on === "mail" ? { on, sender, subject, words, mentions_me: aboutMe, urgent: was?.on === "mail" && Boolean(was.urgent) }
    // The message it waits on an answer to goes with its room.
    : { on, sender, words, room: Number(room), answer_to: String(was?.room) === room ? (was?.answer_to ?? null) : null };
  const same = on === (was?.on ?? "time") && (!timed || sameTime) && (on === "time" || JSON.stringify(wait) === JSON.stringify({ ...wait, ...was }));
  const ready = Boolean(title.trim() && purpose.trim()) && (!timed || Boolean(date && time)) && (on === "time" ? true : on === "message" ? Boolean(room) : Boolean(sender.trim() || subject.trim() || words.trim() || aboutMe || wait?.urgent));
  // Only what changed goes: new words alone leave its time, and a late one, as they are.
  const submit = () => save.mutate({ id: wakeup.id, title: title.trim(), purpose: purpose.trim(), ...(same ? {} : { ...(wait ? { waits_for: wait } : {}), ...(timed ? { when: `${date}T${time}` } : {}) }) }, { onSuccess: onDone });
  return (
    <RoutineFrame inPlace={{ onCancel: onDone }} name={title} nameLabel={t("wakeup.title")} onName={(name) => setTitle(name.slice(0, TITLE_LENGTH))} ready={ready} pending={save.isPending} error={save.error} submit={t("settings.save")} onSubmit={submit}>
      <Field label={t("routine.does")}>{({ invalid, ...control }) => <Textarea invalid={invalid} rows={4} maxLength={1000} value={purpose} onChange={(event) => setPurpose(event.target.value)} {...control} />}</Field>
      <Field label={t("routine.starts")}>
        {({ invalid, id }) => (
          <div className="grid grid-cols-3 gap-2">
            <Select id={id} label={t("routine.starts")} invalid={invalid} value={on} options={KINDS.map((kind) => ({ value: kind.value, label: t(kind.label) }))} onChange={(value) => setOn(value as On)} />
            {timed ? <DateField label={t("schedules.date")} value={date} onChange={setDate} /> : null}
            {timed ? <TimeField label={t("schedules.time")} value={time} onChange={setTime} /> : null}
          </div>
        )}
      </Field>
      {on === "message" ? <Field label={t("routines.wait.room")}>{({ invalid, id }) => <Select id={id} label={t("routines.wait.room")} invalid={invalid} value={room} options={rooms.map((row) => ({ value: String(row.id), label: row.name }))} onChange={setRoom} />}</Field> : null}
      {on === "time" ? null : <Field label={t("triggers.match.from")}>{({ invalid, ...control }) => <Input invalid={invalid} value={sender} onChange={(event) => setSender(event.target.value)} {...control} />}</Field>}
      {on === "mail" ? <Field label={t("triggers.match.subject")}>{({ invalid, ...control }) => <Input invalid={invalid} value={subject} onChange={(event) => setSubject(event.target.value)} {...control} />}</Field> : null}
      {on === "time" ? null : <Field label={t("triggers.match.words")}>{({ invalid, ...control }) => <Input invalid={invalid} value={words} onChange={(event) => setWords(event.target.value)} {...control} />}</Field>}
      {on === "mail" ? <Checkbox label={t("triggers.match.me")} checked={aboutMe} onChange={setAboutMe} /> : null}
    </RoutineFrame>
  );
}

/** What a chat was asked to do later: once, at a time or when something comes. */
export function WakeUpPage({ id }: { id: number }) {
  const found = useWakeUp(id);
  const router = useRouter();
  const editing = useSearchParams().get("edit") !== null;
  const time = useRunTime();
  const relative = useRelativeTime();
  const { items, dialogs } = useRoutineActions({ onRemoved: () => router.push("/agent/schedules") });
  const { mutate: act } = useWakeUpAction();
  const failed = found.data?.status === "failed";
  // Opening it is looking, as with a routine: one that failed no longer needs them.
  useEffect(() => {
    if (failed) act({ action: "seen", id });
  }, [failed, act, id]);
  if (found.isPending) return <Loading />;
  if (!found.data) return <Gone />;
  const wakeup = found.data;
  const here = `/agent/schedules/wakeup/${id}`;
  const open = wakeup.status === "waiting" || wakeup.status === "queued" || wakeup.status === "missed";
  const state = wakeup.status === "waiting" ? (wakeup.due ? relative(wakeup.due) : "") : t(`routines.state.${wakeup.status}` as StringKey);
  const over = wakeup.status === "done" || wakeup.status === "failed";
  const runs: RoutineRunRow[] = over || wakeup.status === "running" ? [{ id: wakeup.id, time: wakeup.ran ?? wakeup.due ?? wakeup.set_at, status: wakeup.status, session: wakeup.session, summary: wakeup.error, ...(over ? { result: wakeup.status === "failed" ? "failed" as const : "done" as const } : {}) }] : [];
  return (
    <section data-page aria-label={wakeup.title} className="page-frame">
      {editing && open ? <EditWakeUp key={id} wakeup={wakeup} onDone={() => router.replace(here)} /> : (
        <RoutineView
          name={wakeup.title}
          items={items({ wakeup })}
          onEdit={open ? () => router.replace(`${here}?edit=1`) : undefined}
          facts={
            <>
              {wakeup.purpose !== wakeup.title ? <Fact name={t("routine.does")}>{wakeup.purpose}</Fact> : null}
              <Fact name={t("routine.starts")}>{startWords(wakeup.due ? t("routines.once", { when: time(wakeup.due, t("routines.today.word")) }) : "", wakeup.waits_text ?? "")}{state ? <span className="ml-3 text-ink-muted">{state}</span> : null}</Fact>
              <Fact name={t("routines.view.chat")}><SessionLink session={wakeup.session}>{wakeup.chat || t("triggers.chat")}</SessionLink></Fact>
              {wakeup.error ? <Fact name={t("routine.result")}>{wakeup.error}</Fact> : null}
            </>
          }
        >
          <Recent><RunList runs={runs} again={false} /></Recent>
        </RoutineView>
      )}
      {dialogs}
    </section>
  );
}

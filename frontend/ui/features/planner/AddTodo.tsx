"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { useSaveTodo } from "@/ui/client/work";
import { NO_DATE, type When } from "@/ui/client/todos";
import { Icon, type IconName } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Reveal } from "@/ui/primitives/Motion";
import { BareInput, BareTextarea } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";
import { WhenPicker, WhenWords } from "./WhenPicker";
import { NOBODY, WhoPicker, whoWords, type Who } from "./WhoPicker";

function Choice({ icon, set, children, ...props }: { icon: IconName; set: boolean; children: ReactNode } & Omit<React.ComponentProps<typeof Button>, "children">) {
  return (
    <Button variant="quiet" {...props} className="min-w-0 px-2 font-normal">
      <Icon name={icon} className="h-4 w-4 shrink-0" />
      <span className={`flex min-w-0 items-center gap-2 ${set ? "text-ink-primary" : "text-ink-muted"}`}>{children}</span>
    </Button>
  );
}

/** The words stay exactly as typed: when, who and a note are set by clicking, never read from them. */
export function AddTodo({ now, onWhen, onAdded }: { now: string; onWhen: (when: When) => void; onAdded: (added: { when: When; who: Who }) => void }) {
  const save = useSaveTodo();
  const [open, setOpen] = useState(false);
  const [picking, setPicking] = useState<"when" | "who" | null>(null);
  const [title, setTitle] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [when, setWhen] = useState(NO_DATE);
  const [who, setWho] = useState(NOBODY);
  const box = useRef<HTMLFormElement>(null);
  const line = useRef<HTMLInputElement>(null);
  const words = useRef<HTMLTextAreaElement>(null);
  const today = now.slice(0, 10);
  const begun = Boolean(title.trim() || note?.trim() || when.due || who.person || who.room);

  const pressed = useRef(false);
  const leave = (to: Node | null) => { if (!begun && !picking && !box.current?.contains(to)) setOpen(false); };
  // A press outside closes it only once let go: closing slides the list up, away from the click.
  useEffect(() => {
    if (!open) return;
    const down = () => { pressed.current = true; };
    const up = () => setTimeout(() => { pressed.current = false; leave(document.activeElement); });
    document.addEventListener("pointerdown", down, true);
    document.addEventListener("pointerup", up, true);
    document.addEventListener("pointercancel", up, true);
    return () => {
      document.removeEventListener("pointerdown", down, true);
      document.removeEventListener("pointerup", up, true);
      document.removeEventListener("pointercancel", up, true);
    };
  });

  const pickWhen = (next: When) => { setWhen(next); onWhen(next); };
  const clear = () => { setTitle(""); setNote(null); pickWhen(NO_DATE); setWho(NOBODY); };
  const add = () => {
    if (!title.trim() || save.isPending) return;
    save.mutate({ title: title.trim(), ...when, ...(note?.trim() ? { notes: note.trim() } : {}), ...(who.person ? { asked_by: who.person } : {}), ...(who.room ? { room: who.room.id } : {}) }, { onSuccess: () => { onAdded({ when, who }); clear(); line.current?.focus(); } });
  };
  const writeNote = () => { setNote(note ?? ""); requestAnimationFrame(() => words.current?.focus()); };
  const passed = when.due && when.time && when.repeat === "none" && `${when.due}T${when.time}` < now;
  return (
    <form
      ref={box}
      aria-label={t("todo.add")}
      data-testid="add-todo"
      data-open={open || undefined}
      onSubmit={(event) => { event.preventDefault(); add(); }}
      onFocus={() => setOpen(true)}
      onBlur={(event) => { if (!pressed.current) leave(event.relatedTarget); }}
      onKeyDown={(event) => {
        // A picker's own Escape bubbles here through React, though it isn't inside this box.
        if (event.key !== "Escape" || !box.current?.contains(event.target as Node)) return;
        clear();
        line.current?.blur();
        setOpen(false);
      }}
      className={`flex flex-col rounded-lg border transition-colors duration-fast ${open ? "border-line-subtle bg-surface-raised shadow-overlay" : "border-transparent bg-surface-sunken"}`}
    >
      <div className="flex items-center gap-3 py-2 pl-4 pr-2">
        <Icon name="add" className="h-4 w-4 shrink-0 text-ink-muted" />
        <BareInput
          ref={line}
          aria-label={t("todo.add.what")}
          placeholder={t(open ? "todo.add.what" : "todo.add")}
          value={title}
          maxLength={500}
          onChange={(event) => setTitle(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Enter" && event.shiftKey) { event.preventDefault(); writeNote(); } }}
          className="h-control min-w-0 flex-1 text-lg outline-none"
        />
        {open ? <Button type="submit" variant="primary" loading={save.isPending} disabled={!title.trim()}>{t("todo.add")}</Button> : null}
      </div>
      <Reveal open={open}>
        {note === null ? null : (
          <div className="flex pb-2 pl-7 pr-4">
            <BareTextarea ref={words} rows={2} aria-label={t("todo.note")} placeholder={t("todo.note.placeholder")} value={note} maxLength={20000} onChange={(event) => setNote(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) { event.preventDefault(); add(); } }} className="min-w-0 flex-1 text-md text-ink-secondary outline-none" />
          </div>
        )}
        <div className="flex flex-wrap items-center gap-1 pb-2 pl-6 pr-2 pt-1">
          <WhenPicker value={when} now={now} open={picking === "when"} onOpenChange={(next) => setPicking(next ? "when" : null)} onChange={pickWhen} trigger={<Choice icon="date" set={Boolean(when.due)} aria-label={when.due ? undefined : t("todo.when")}>{when.due ? <WhenWords when={when} today={today} /> : t("todo.when")}</Choice>} />
          <WhoPicker value={who} open={picking === "who"} onOpenChange={(next) => setPicking(next ? "who" : null)} onChange={setWho} trigger={<Choice icon={who.room && !who.person ? "roomGroup" : "person"} set={Boolean(whoWords(who))}><span className="max-w-field-wide truncate">{whoWords(who) || t("todo.who")}</span></Choice>} />
          <Choice icon="note" set={Boolean(note?.trim())} aria-pressed={note !== null} onClick={writeNote}>{t("todo.note")}</Choice>
          {passed ? <span role="status" className="px-2 text-sm font-medium text-status-warning">{t("todo.time.passed")}</span> : null}
        </div>
      </Reveal>
      {save.isError ? <div className="p-3 pt-0"><ErrorState title={t("planner.saveFailed")} description={save.error.message} /></div> : null}
    </form>
  );
}

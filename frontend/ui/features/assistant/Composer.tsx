"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent, type MutableRefObject, type ReactNode, type Ref } from "react";
import { useRunSchedule } from "@/ui/client/work";
import { Icon } from "@/ui/icons";
import { t } from "@/ui/strings";
import { SuggestList } from "@/ui/primitives/Menu";
import { Swap } from "@/ui/primitives/Motion";
import { BareTextarea, Pressable } from "@/ui/primitives/Pressable";
import { useToast } from "@/ui/primitives/Toast";
import { DropPlace } from "@/ui/primitives/ThingTile";
import type { Attached } from "@/ui/shell/things";
import { AttachedTiles, type Attaching } from "./Attaching";
import { AttachMenu } from "./AttachMenu";
import { SCREEN_ACTIONS, useSuggestions, type Pick } from "./ChatSuggest";
import { typingAt } from "./typing";

export type ScreenAction = (typeof SCREEN_ACTIONS)[number];
const SCHEDULE = "schedule:";

/** / and @ anywhere in the message: the list for the word at the cursor, and what picking does.
 *  A name to type goes into the text; a thing found by search is attached, so the agent reads
 *  exactly it; a routine runs; new and compact are done by the screen. */
function useSlashAt({ value, onChange, onPoint, onAction, field }: { value: string; onChange: (value: string) => void; onPoint?: (items: readonly Attached[]) => void; onAction?: (action: ScreenAction) => void; field: MutableRefObject<HTMLTextAreaElement | null> }) {
  const toast = useToast();
  const run = useRunSchedule();
  const [caret, setCaret] = useState(0);
  const [active, setActive] = useState(0);
  // Esc closes the list for this word; typing on opens it again.
  const [closedAt, setClosedAt] = useState<number | null>(null);
  const typing = typingAt(value, Math.min(caret, value.length));
  const open = typing && closedAt !== typing.start ? typing : null;
  const { groups, picks } = useSuggestions(open, { canPoint: Boolean(onPoint), actions: onAction ? SCREEN_ACTIONS : [] });
  const shown = Math.min(active, Math.max(picks.length - 1, 0));
  const replace = (insert: string) => {
    if (!open) return;
    const next = value.slice(0, open.start) + insert + value.slice(caret);
    onChange(next);
    const at = open.start + insert.length;
    setCaret(at);
    requestAnimationFrame(() => field.current?.setSelectionRange(at, at));
  };
  const pick = ({ entry }: Pick) => {
    setActive(0);
    if (entry.kind === "routine" && entry.ref?.startsWith(SCHEDULE)) {
      replace("");
      run.mutate(Number(entry.ref.slice(SCHEDULE.length)), { onSuccess: () => toast({ title: t("suggest.routineStarted", { title: entry.title }) }), onError: () => toast({ title: t("suggest.routineFailed", { title: entry.title }) }) });
    } else if (entry.kind === "action" && (SCREEN_ACTIONS as readonly string[]).includes(entry.name)) {
      replace("");
      onAction?.(entry.name as ScreenAction);
    } else if (entry.ref) {
      replace("");
      onPoint?.([{ ref: entry.ref, label: entry.title }]);
    } else {
      replace(`${open?.sign ?? ""}${entry.name} `);
    }
  };
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>): boolean => {
    if (!open || !picks.length) return false;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setActive((shown + (event.key === "ArrowDown" ? 1 : picks.length - 1)) % picks.length);
      return true;
    }
    if ((event.key === "Enter" && !event.shiftKey) || event.key === "Tab") {
      event.preventDefault();
      const chosen = picks[shown];
      if (chosen) pick(chosen);
      return true;
    }
    if (event.key === "Escape") {
      event.preventDefault();
      setClosedAt(open.start);
      return true;
    }
    return false;
  };
  const track = (node: HTMLTextAreaElement) => setCaret(node.selectionStart);
  // Any typing opens it again, as the Esc comment above says. Kept closed by position alone, it
  // stayed shut for the rest of a chat: after sending, a new / sits where the old one was.
  const reset = () => {
    setActive(0);
    setClosedAt(null);
  };
  return { open: open && picks.length ? open : null, groups, picks, active: shown, pick, onKeyDown, track, reset };
}

const ACTION = "flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-ink-secondary transition-colors duration-fast hover:bg-hover hover:text-ink-primary disabled:cursor-not-allowed disabled:bg-transparent disabled:text-ink-faint";

/** Where the person writes, with what goes beside the words. Enter sends and Shift+Enter starts a
 *  new line. Sent while something attached is still being read, it goes as soon as that's done. */
export function Composer({ value, onChange, onSubmit, busy = false, onStop, stopping = false, disabled = false, attaching, placeholder, label, autoFocus = false, inputRef, leading, trailing, notice, onAction }: { value: string; onChange: (value: string) => void; onSubmit: () => void; busy?: boolean; onStop?: () => void; stopping?: boolean; disabled?: boolean; attaching?: Attaching | undefined; placeholder: string; label: string; autoFocus?: boolean; inputRef?: Ref<HTMLTextAreaElement>; leading?: ReactNode; trailing?: ReactNode; notice?: ReactNode; onAction?: (action: ScreenAction) => void }) {
  const field = useRef<HTMLTextAreaElement | null>(null);
  const list = useId();
  const suggest = useSlashAt({ value, onChange, field, ...(attaching ? { onPoint: attaching.add } : {}), ...(onAction ? { onAction } : {}) });
  const waiting = attaching?.waiting ?? false;
  const [asked, setAsked] = useState(false);
  const submit = () => (waiting ? setAsked(Boolean(value.trim())) : onSubmit());
  const latest = useRef(onSubmit);
  latest.current = onSubmit;
  useEffect(() => {
    if (!asked || waiting) return;
    setAsked(false);
    latest.current();
  }, [asked, waiting]);
  const bind = (node: HTMLTextAreaElement | null) => {
    field.current = node;
    if (typeof inputRef === "function") inputRef(node);
    else if (inputRef) (inputRef as MutableRefObject<HTMLTextAreaElement | null>).current = node;
  };
  return (
    <form
      className="relative flex flex-col gap-1 rounded-lg border border-line-subtle bg-surface-raised p-2 shadow-raised transition-colors duration-fast focus-within:border-line-strong"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      {suggest.open ? <SuggestList id={list} label={t(suggest.open.sign === "/" ? "suggest.slash" : "suggest.at")} groups={suggest.groups} active={suggest.active} onPick={(row) => { const chosen = suggest.picks.find((item) => item.row.id === row.id); if (chosen) suggest.pick(chosen); }} hint={t("suggest.hint")} /> : null}
      {attaching ? <AttachedTiles attaching={attaching} /> : null}
      {attaching?.over ? <DropPlace label={t("chat.attach.drop")} /> : null}
      <BareTextarea
        ref={bind}
        aria-label={label}
        // Stays a textbox (it's where the message is written); the list it opens is named here.
        aria-controls={suggest.open ? list : undefined}
        aria-activedescendant={suggest.open ? `${list}-${suggest.active}` : undefined}
        aria-autocomplete="list"
        placeholder={placeholder}
        rows={2}
        value={value}
        disabled={disabled || (busy && !onStop)}
        // eslint-disable-next-line jsx-a11y/no-autofocus -- only when the person just opened the chat
        autoFocus={autoFocus}
        {...(attaching ? { onPaste: attaching.onPaste } : {})}
        onChange={(event) => { setAsked(false); onChange(event.target.value); suggest.track(event.target); suggest.reset(); }}
        onSelect={(event) => suggest.track(event.currentTarget)}
        onKeyDown={(event) => {
          if (suggest.onKeyDown(event)) return;
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            submit();
          }
        }}
        className="chat-field w-full bg-transparent px-1 py-1 text-md text-ink-primary outline-none placeholder:text-ink-muted disabled:cursor-not-allowed disabled:opacity-50"
      />
      <div className="flex items-center gap-1">
        {attaching ? <AttachMenu attaching={attaching} /> : null}
        {leading}
        <div className="flex min-w-0 flex-1 items-center justify-end gap-1">
          {trailing}
          <Swap value={busy && !value.trim()}>
            {busy && !onStop ? <span role="status" aria-label={t("generation.preparing")} className={ACTION}><Icon name="loading" className="h-3 w-3 animate-spin motion-reduce:animate-none" /></span> : busy && !value.trim() ? (
              <Pressable aria-label={t("sessions.stop")} disabled={stopping} onClick={onStop} className={ACTION}>
                <Icon name="stop" className="h-3 w-3" />
              </Pressable>
            ) : (
              <Pressable type="submit" aria-label={t(busy ? "chat.queue.add" : "sessions.send")} disabled={disabled || !value.trim()} aria-busy={asked || undefined} className={ACTION}>
                <Icon name={asked ? "loading" : "moveUp"} className={asked ? "h-3 w-3 animate-spin motion-reduce:animate-none" : "h-4 w-4"} />
              </Pressable>
            )}
          </Swap>
        </div>
      </div>
      {notice}
    </form>
  );
}

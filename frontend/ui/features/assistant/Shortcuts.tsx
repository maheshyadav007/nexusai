"use client";

import { useEffect, useState } from "react";
import { Dialog } from "@/ui/primitives/Dialog";
import { Kbd } from "@/ui/primitives/Kbd";
import { t, type StringKey } from "@/ui/strings";
import { useAssistant } from "./AssistantProvider";

// The one list of what the keyboard does in the app, shown on ? (TODO 4c). The search box handles
// its own ⌘/Ctrl+K and lists, the message box and dialogs their own keys; this names them all.
const SHORTCUTS: readonly [StringKey, readonly string[]][] = [
  ["shortcuts.newChat", ["mod", "N"]],
  ["shortcuts.search", ["mod", "K"]],
  ["shortcuts.send", ["Enter"]],
  ["shortcuts.newLine", ["Shift", "Enter"]],
  ["shortcuts.list", ["↑", "↓"]],
  ["shortcuts.open", ["Enter"]],
  ["shortcuts.back", ["Esc"]],
  ["shortcuts.matters.move", ["↑", "↓"]],
  ["shortcuts.matters.keep", ["K"]],
  ["shortcuts.matters.done", ["D"]],
  ["shortcuts.matters.notForMe", ["X"]],
  ["shortcuts.this", ["?"]],
];

export const typing = (target: EventTarget | null) =>
  target instanceof HTMLElement && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));

/** ? shows every shortcut and ⌘/Ctrl+N starts a new chat, from anywhere that isn't a text field. */
export function Shortcuts() {
  const assistant = useAssistant();
  const [open, setOpen] = useState(false);
  const [mac, setMac] = useState(false);
  useEffect(() => setMac(/Mac/i.test(navigator.platform)), []);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && !event.altKey && event.key.toLowerCase() === "n") {
        event.preventDefault();
        assistant.newChat();
        return;
      }
      if (event.key === "?" && !event.metaKey && !event.ctrlKey && !typing(event.target)) {
        event.preventDefault();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [assistant]);
  return (
    <Dialog title={t("shortcuts.title")} open={open} onOpenChange={setOpen}>
      <ul data-testid="shortcuts" className="flex flex-col">
        {SHORTCUTS.map(([what, keys]) => (
          <li key={what} className="flex items-center justify-between gap-4 py-2 text-md text-ink-primary">
            {t(what)}
            <span className="flex gap-1">{keys.map((key) => <Kbd key={key}>{key === "mod" ? t(mac ? "shortcuts.cmd" : "shortcuts.ctrl") : key}</Kbd>)}</span>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}

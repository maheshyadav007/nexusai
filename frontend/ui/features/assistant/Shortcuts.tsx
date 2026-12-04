"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Dialog } from "@/ui/primitives/Dialog";
import { Kbd } from "@/ui/primitives/Kbd";
import { desktopApi } from "@/ui/client/desktop";
import { t, type StringKey } from "@/ui/strings";
import { useAssistant } from "./AssistantProvider";
import { focusWhenThere } from "./focusWhenThere";

// The one list of what the keyboard does in the app, shown on ? (TODO 4c). The search box handles
// its own ⌘/Ctrl+K and lists, the message box and dialogs their own keys; this names them all.
const SHORTCUTS: readonly [StringKey, readonly string[]][] = [
  ["shortcuts.openChat", ["tapTwice"]],
  ["shortcuts.newChat", ["mod", "N"]],
  ["shortcuts.search", ["mod", "K"]],
  ["shortcuts.settings", ["mod", ","]],
  ["shortcuts.settingsSearch", ["/"]],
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

// Two taps of the key within this long, with nothing else pressed between, open the chat.
const TAP_MS = 400;

/** Opens the chat with the cursor in its message box. */
function openChat(setOpen: (open: boolean) => void) {
  setOpen(true);
  // The box appears with the panel; it's focused once it's there, however long that takes.
  focusWhenThere(() => document.querySelector<HTMLTextAreaElement>('[data-testid="assistant-dock"] textarea'));
}

export const typing = (target: EventTarget | null) =>
  target instanceof HTMLElement && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));

/** ? shows every shortcut and ⌘/Ctrl+N starts a new chat, from anywhere that isn't a text field. */
export function Shortcuts() {
  const assistant = useAssistant();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [mac, setMac] = useState(false);
  useEffect(() => setMac(/Mac/i.test(navigator.platform)), []);
  // Double-tapping Ctrl (Option on a Mac) with NexusAI in front opens its chat (2026-12-02). The
  // desktop app hears the key everywhere and says so; in a browser the page listens itself.
  useEffect(() => {
    const desktop = desktopApi();
    if (desktop?.onOpenChat) return desktop.onOpenChat(() => openChat(assistant.setOpen));
    if (desktop) return;
    const key = /Mac/i.test(navigator.platform) ? "Alt" : "Control";
    let last = 0;
    const onDown = (event: KeyboardEvent) => {
      if (event.key !== key || event.repeat) {
        last = 0;
        return;
      }
      const now = event.timeStamp;
      if (last && now - last < TAP_MS) {
        last = 0;
        openChat(assistant.setOpen);
      } else last = now;
    };
    window.addEventListener("keydown", onDown);
    return () => window.removeEventListener("keydown", onDown);
  }, [assistant.setOpen]);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && !event.altKey && event.key === ",") {
        event.preventDefault();
        router.push("/settings");
        return;
      }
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
  }, [assistant, router]);
  return (
    <Dialog title={t("shortcuts.title")} open={open} onOpenChange={setOpen}>
      <ul data-testid="shortcuts" className="flex flex-col">
        {SHORTCUTS.map(([what, keys]) => (
          <li key={what} className="flex items-center justify-between gap-4 py-2 text-md text-ink-primary">
            {t(what)}
            <span className="flex gap-1">{keys.map((key) => <Kbd key={key}>{key === "mod" ? t(mac ? "shortcuts.cmd" : "shortcuts.ctrl") : key === "tapTwice" ? t(mac ? "shortcuts.tapTwice.mac" : "shortcuts.tapTwice") : key}</Kbd>)}</span>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}

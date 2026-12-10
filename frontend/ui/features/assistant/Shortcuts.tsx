"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Dialog } from "@/ui/primitives/Dialog";
import { Kbd } from "@/ui/primitives/Kbd";
import { desktopApi } from "@/ui/client/desktop";
import { canGoBack } from "@/ui/shell/history";
import { t, type StringKey } from "@/ui/strings";
import { useAssistant } from "./AssistantProvider";
import { focusWhenThere } from "./focusWhenThere";
import { nextChatStep, type Shown } from "./chatToggle";

// The one list of what the keyboard does in the app, shown on ? (TODO 4c). The search box handles
// its own ⌘/Ctrl+K and lists, the message box and dialogs their own keys; this names them all.
const SHORTCUTS: readonly [StringKey, readonly string[]][] = [
  ["shortcuts.openChat", ["tapTwice"]],
  ["shortcuts.newChat", ["mod", "N"]],
  ["shortcuts.search", ["mod", "K"]],
  ["shortcuts.settings", ["mod", ","]],
  ["shortcuts.goBack", ["mod", "["]],
  ["shortcuts.settingsSearch", ["/"]],
  ["shortcuts.send", ["Enter"]],
  ["shortcuts.newLine", ["Shift", "Enter"]],
  ["shortcuts.list", ["↑", "↓"]],
  ["shortcuts.open", ["Enter"]],
  ["shortcuts.back", ["Esc"]],
  ["shortcuts.mail.move", ["J", "K"]],
  ["shortcuts.mail.archive", ["E"]],
  ["shortcuts.mail.delete", ["#"]],
  ["shortcuts.mail.star", ["S"]],
  ["shortcuts.mail.unread", ["U"]],
  ["shortcuts.mail.select", ["X"]],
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
  const pathname = usePathname();
  const shown = useRef<Shown | null>(null);
  // Read when the key is pressed, so the listeners below don't restart on every page.
  const latest = useRef({ open: assistant.open, pathname, returnTo: assistant.returnTo });
  latest.current = { open: assistant.open, pathname, returnTo: assistant.returnTo };
  const [open, setOpen] = useState(false);
  const [mac, setMac] = useState(false);
  useEffect(() => setMac(/Mac/i.test(navigator.platform)), []);
  // Double-tapping Ctrl (Option on a Mac) with NexusAI in front opens its chat (2026-12-02), and
  // again puts it away; the next double tap brings it back as it was, panel or full page
  // (2026-12-05). The desktop app hears the key everywhere and says so; in a browser the page
  // listens itself.
  useEffect(() => {
    const toggle = () => {
      const { open, pathname: path, returnTo } = latest.current;
      const fullPage = path.startsWith("/agent/sessions/") ? `${path}${window.location.search}` : null;
      const step = nextChatStep({ open, fullPage, shown: shown.current });
      if ("minimise" in step) {
        shown.current = step.minimise;
        assistant.setOpen(false);
        if ("page" in step.minimise) router.push(returnTo);
        return;
      }
      if ("page" in step.restore) router.push(step.restore.page);
      else openChat(assistant.setOpen);
    };
    const desktop = desktopApi();
    // The desktop sends this only with NexusAI in front (anywhere else it opens quick ask).
    if (desktop?.onOpenChat) return desktop.onOpenChat(toggle);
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
        toggle();
      } else last = now;
    };
    window.addEventListener("keydown", onDown);
    return () => window.removeEventListener("keydown", onDown);
  }, [assistant.setOpen, router]);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && !event.altKey && event.key === "[" && !typing(event.target)) {
        event.preventDefault();
        if (canGoBack()) router.back();
        return;
      }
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

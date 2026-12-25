import type { ComponentType } from "react";

// Features name an icon by what it's for. Every icon set in ./sets draws each of these, and
// TypeScript refuses a set that misses one, so a set can be swapped in whole.
export const ICON_NAMES = [
  "roomPin", "roomUnpin", "eye", "eyeOff", "activity", "lockedChat", "pin", "unpin", "repeat", "more", "thinking", "copy", "download",
  "skipped", "connectors", "cockpit", "compact", "like", "dislike", "retry", "previous", "edit",
  "stop", "pause", "play", "skipNext", "minimize", "fewer", "openFull", "newChat", "chat", "followUp", "file", "priority", "important",
  // The Priority view: a folder with settings, since it's chosen by what each folder says.
  "priorityView",
  "starred", "reply", "replyAll", "forward", "trash", "add", "markUnread", "folder",
  // The two kinds of folder a person or the AI makes: filed by rules, or sorted by the AI.
  "folderRule", "folderSmart",
  // A label on the server, such as a Gmail label: mail the person tagged, not a folder the app files into.
  "label",
  // The two homes, what the AI reads and what it skips; mail tools send, and invitations.
  "readByAi", "keptFromAi", "automated", "calendar", "moreFolders", "allMail",
  "agent", "all", "approvals", "archive", "attachment", "categories", "channel", "check",
  // Mark all as read: a double tick, an action, not a ticked setting (2026-12-11).
  "markRead",
  // Narrow what a list shows (Unread, Starred, words): a funnel, not search (2026-12-11).
  "filter",
  "chevronDown", "soundOn", "soundOff", "chevronLeft", "info", "chevronRight", "close", "collapse", "zoomIn", "zoomOut", "fit",
  // Shows or hides the sidebar, open or closed: a window with its side pane (2026-12-05).
  "sidebar",
  "customize", "documents", "drafts", "error", "expand", "flag", "fromEmail", "grip", "inbox",
  "loading", "logs", "memory", "mention", "moveDown", "moveUp", "notifications", "notificationsOff", "offline", "panels",
  "reminders", "schedules", "date", "time", "search", "sent", "sessions", "settings", "tasks",
  "background", "today", "uploaded",
  // Built-in integrations: the apps on this computer, and a browser.
  "computer", "globe",
  // The island while nothing runs: Posty off duty.
  "chilling",
  // A file by what's in it: text (PDFs, letters), a picture, a table, code or a web page, an archive.
  "fileText", "fileImage", "fileTable", "fileCode", "fileArchive",
  // Help and guide, and the dark theme's switch in the account menu.
  "help", "darkMode",
  // Who asked for a to-do, and a note on one (2026-12-24).
  "person", "note",
  // Message rooms: a group, a channel or announcements, read only, and a bot (2026-12-17).
  "roomGroup", "roomChannel", "readOnly", "bot",
] as const;

export type IconName = (typeof ICON_NAMES)[number];

// weight "fill" is a chosen row's icon; a set without weights draws it as usual.
export type Glyph = ComponentType<{ className?: string; "aria-hidden"?: boolean; weight?: "regular" | "fill" }>;

export type IconSet = Readonly<Record<IconName, Glyph>>;

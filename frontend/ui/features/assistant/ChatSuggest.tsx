"use client";

import type { ChatEntry } from "@/ui/client/contracts.generated";
import { useShortDate } from "@/ui/client/format";
import { useChatEntries, useChatThings } from "@/ui/client/sessions";
import { useDeveloperOptions } from "@/ui/client/settings";
import type { IconName } from "@/ui/icons";
import type { SuggestRow } from "@/ui/primitives/Menu";
import { t, type StringKey } from "@/ui/strings";
import type { Typing } from "./typing";

const ICONS: Readonly<Record<ChatEntry["kind"], IconName>> = { skill: "memory", routine: "schedules", action: "chat", agent: "chat", mail: "allMail", matter: "folder", task: "tasks", document: "documents", person: "eye" };
const ACTION_ICONS: Readonly<Record<string, IconName>> = { new: "add", compact: "compact", "save-as-skill": "memory", "save-as-routine": "schedules", routine: "schedules", remember: "starred", prompt: "eye" };
// Done by the chat screen itself, so offered only where the screen can do them.
export const SCREEN_ACTIONS = ["new", "compact", "prompt"] as const;
// Shown only with developer options on (TODO 38).
const DEVELOPER_ACTIONS = new Set(["prompt"]);

export interface Pick {
  row: SuggestRow;
  entry: ChatEntry;
}

/** The groups the menu shows for what's being typed, from the one registry. */
export function useSuggestions(typing: Typing | null, { canPoint, actions }: { canPoint: boolean; actions: readonly string[] }) {
  const entries = useChatEntries().data;
  const developer = useDeveloperOptions();
  const day = useShortDate();
  const things = useChatThings(typing?.sign === "@" && canPoint ? typing.word : "").data?.items ?? [];
  if (!typing || !entries) return { groups: [], picks: [] as Pick[] };
  const word = typing.word.toLowerCase();
  const matches = (entry: ChatEntry) => !word || entry.name.includes(word) || entry.title.toLowerCase().includes(word);
  // What's typed is shown for things with a name to type; a thing found by search shows its title.
  const named = (entry: ChatEntry) => ["skill", "routine", "action", "agent"].includes(entry.kind);
  const row = (entry: ChatEntry, sign: string): Pick => ({
    entry,
    row: { id: `${entry.kind}:${entry.ref ?? entry.name}`, icon: entry.kind === "action" ? (ACTION_ICONS[entry.name] ?? "chat") : ICONS[entry.kind], title: named(entry) ? `${sign}${entry.name}` : entry.title, line: [entry.line, entry.date ? day(entry.date) : ""].filter(Boolean).join(" · "), kind: t(`suggest.kind.${entry.kind}` as StringKey) },
  });
  const slash = entries.slash.filter(matches).filter((entry) => entry.kind !== "routine" || entry.ref).filter((entry) => entry.kind !== "action" || !(SCREEN_ACTIONS as readonly string[]).includes(entry.name) || actions.includes(entry.name)).filter((entry) => developer || !DEVELOPER_ACTIONS.has(entry.name));
  const groups: { title: string; picks: Pick[] }[] =
    typing.sign === "/"
      ? [
          { title: t("suggest.skills"), picks: slash.filter((entry) => entry.kind === "skill").map((entry) => row(entry, "/")) },
          { title: t("suggest.routines"), picks: slash.filter((entry) => entry.kind === "routine").map((entry) => row(entry, "/")) },
          { title: t("suggest.chat"), picks: slash.filter((entry) => entry.kind === "action").map((entry) => row(entry, "/")) },
        ]
      : [
          { title: t("suggest.agents"), picks: entries.at.filter(matches).map((entry) => row(entry, "@")) },
          { title: t("suggest.mail"), picks: things.filter((entry) => entry.kind === "mail").map((entry) => row(entry, "@")) },
          { title: t("suggest.work"), picks: things.filter((entry) => ["matter", "task", "document"].includes(entry.kind)).map((entry) => row(entry, "@")) },
          { title: t("suggest.people"), picks: things.filter((entry) => entry.kind === "person").map((entry) => row(entry, "@")) },
        ];
  const shown = groups.filter((group) => group.picks.length);
  return { groups: shown.map((group) => ({ title: group.title, rows: group.picks.map((pick) => pick.row) })), picks: shown.flatMap((group) => group.picks) };
}

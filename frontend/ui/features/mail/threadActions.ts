"use client";

import { useLeadName } from "@/ui/client/home";
import { useRouter } from "next/navigation";
import { useContext } from "react";
import type { ThreadRow } from "@/ui/client/contracts.generated";
import { useCategories, useNotAboutMe, useSetCategory, useSetFlag, useSetRead, useToInbox } from "@/ui/client/mail";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { useHideFromAi } from "@/ui/features/mail/HideFromAi";
import type { MenuItem } from "@/ui/primitives/Menu";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";

/** What can be done to a conversation. The right-click menu and any toolbar read this one list.
 *  Kept private, it can be let back; otherwise hidden, from here or with its sender. */
export { useMoveWithUndo } from "@/ui/shell/mailMoves";

import { useMoveWithUndo } from "@/ui/shell/mailMoves";
import { mailThing } from "@/ui/shell/things";
import { PickedContext } from "./listOrder";

export function useThreadActions(thread: ThreadRow, hidden = false, from: "inbox" | "archive" = "inbox"): MenuItem[] {
  const moveWithUndo = useMoveWithUndo();
  const picked = useContext(PickedContext);
  const categories = useCategories();
  const setCategory = useSetCategory();
  const folders = (categories.data?.categories ?? []).filter((item) => item.name !== thread.category).map((item) => ({ id: `move-${item.name}`, label: item.name, onSelect: () => setCategory.mutate({ id: thread.id, category: item.name }, { onError: failed }) }));
  const router = useRouter();
  const setRead = useSetRead();
  const setFlag = useSetFlag();
  const toInbox = useToInbox();
  const toast = useToast();
  const lead = useLeadName();
  const assistant = useAssistant();
  const hide = useHideFromAi();
  const notAboutMe = useNotAboutMe();
  const failed = (error: Error) => toast({ title: error.message, tone: "danger" });
  // Back where the person reads, and the AI with it. Always is offered after, for the sender.
  const backToInbox = () => toInbox.mutate({ id: thread.id }, {
    onError: failed,
    onSuccess: ({ sender }) => toast({ title: t("mail.toInbox.done", { agent: lead }), ...(sender ? { action: { label: t("mail.toInbox.always", { sender }), run: () => toInbox.mutate({ id: thread.id, always: true }, { onError: failed, onSuccess: () => toast({ title: t("mail.toInbox.alwaysDone", { sender, agent: lead }) }) }) } } : {}) }),
  });
  const unread = thread.unread_count > 0;
  // Let through only because a reply named the person: if it wasn't about them, it goes back
  // behind its folder, and the name that misled can be fixed where who they are is kept.
  const wrongly = () => notAboutMe.mutate({ thread: thread.id }, {
    onError: failed,
    onSuccess: () => toast({ title: t("me.notAboutMe.done"), action: { label: t("me.notAboutMe.fix"), run: () => router.push("/settings?section=me") } }),
  });
  return [
    // On a ticked row it asks about every ticked one, as dragging it carries them all.
    { id: "ask", label: t("files.menu.ask", { agent: lead }), icon: "chat", takesFocus: true, onSelect: () => assistant.add((picked?.has(thread.id) ? [...picked.values()] : [thread]).map(mailThing)) },
    { id: "read", label: t(unread ? "mail.markRead" : "mail.markUnread"), icon: "markUnread", hint: "U", onSelect: () => setRead.mutate({ id: thread.id, read: unread }) },
    { id: "flag", label: t(thread.flagged ? "mail.unflag" : "mail.flag"), icon: "starred", hint: "S", onSelect: () => setFlag.mutate({ id: thread.id, flagged: !thread.flagged }) },
    thread.named
      ? { id: "not-about-me", label: t("me.notAboutMe"), icon: "keptFromAi" as const, onSelect: wrongly }
      : hidden
      ? { id: "inbox", label: t("mail.toInbox"), icon: "readByAi" as const, onSelect: () => hide(thread.id, true) }
      : { id: "hide", label: t("menu.hideFromAi"), icon: "keptFromAi" as const, onSelect: () => hide(thread.id) },
    ...(!hidden && !thread.named && thread.category ? [{ id: "unfile", label: t("mail.unfile"), icon: "inbox" as const, onSelect: backToInbox }] : []),
    ...(folders.length ? [{ id: "move", label: t("mail.moveTo"), icon: "folder" as const, items: folders }] : []),
    { id: "archive", label: t("mail.archive"), icon: "archive", hint: "E", divider: true, onSelect: () => moveWithUndo([thread], "archive", from) },
    { id: "delete", label: t("mail.delete"), icon: "trash", danger: true, hint: "#", onSelect: () => moveWithUndo([thread], "trash", from) },
  ];
}

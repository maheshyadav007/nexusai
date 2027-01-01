"use client";

import { useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import { createContext, use, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import appConfig from "@/app.config.json";
import type { CreateSession } from "@/ui/client/contracts.generated";
import { ApiRequestError, query } from "@/ui/client/api";
import { clearChatDraft, getChatDraft, isManagedSession, setChatDraft, leaveFirstMessage, useAttach, useCreateSession } from "@/ui/client/sessions";
import { useToast } from "@/ui/primitives/Toast";
import { MOST_ATTACHED, type Attached } from "@/ui/shell/things";
import { t } from "@/ui/strings";

interface Start {
  text?: string;
  context?: readonly string[];
  title?: string;
  model?: string | null;
  effort?: string | null;
  agent?: "session" | "interview";
  /** The to-do Posty is asked to do, so the chat ends with it set up as a task. */
  handOver?: string;
  /** It was written in the new chat's box, which is empty again once it's sent. */
  fromDraft?: boolean;
}

// Every page that makes the chat step aside, in one place. Each fires once, when the page changes to
// it, so it never fights the person opening the chat again. Leaving restores their open/closed
// preference. Everything else, an open email included (2026-12-25), has its room beside the chat.
// Integrations is a wide list with its own pages, so the chat steps aside there (2026-12-02),
// and Messages, whose rooms are chats of their own (2026-12-08). Back office is prompts to read
// (2026-12-13). Agents keeps it: a click on a piece of work opens that agent's chat here (2026-12-26).
const NEEDS_ROOM: readonly RegExp[] = [/^\/addons(\/|$)/, /^\/messages(\/|$)/, /^\/backoffice(\/|$)/];
const needsRoom = (path: string) => NEEDS_ROOM.some((rule) => rule.test(path));

interface Assistant {
  /** Whether it's on screen right now. */
  open: boolean;
  ready: boolean;
  /** Attached to the right edge, with the page beside it instead of under it. */
  pinned: boolean;
  returnTo: string;
  draftRevision: number;
  /** Goes up when things are put in the box from the page: the next thing is to ask. */
  added: number;
  session: string | null;
  starting: boolean;
  startingTitle: string | null;
  startingText: string | null;
  startError: string | null;
  setOpen: (open: boolean) => void;
  setPinned: (pinned: boolean) => void;
  openSession: (id: string) => void;
  /** A fresh, empty chat. inPanel false only clears the draft, for the full page. */
  newChat: (inPanel?: boolean) => void;
  /** The chat is gone: a new one takes its place, if it was the one shown here. */
  leave: (id: string) => void;
  /** A new chat with "@handle " already typed, so the message goes to that agent. */
  talkTo: (handle: string) => void;
  /** Words typed into a chat's box for the person to finish, such as "Change the routine …: ". */
  fill: (session: string, text: string) => void;
  openDraft: () => void;
  start: (input: Start) => void;
  /** Puts things in the box of the chat that's open, or of a new one, for the person to ask about. */
  add: (items: readonly Attached[]) => void;
}

const AssistantContext = createContext<Assistant | null>(null);

// Pages that open over the page underneath, from app/(app)/@modal.
const OVERLAYS = ["/settings"];

export function useAssistant(): Assistant {
  const value = use(AssistantContext);
  if (!value) throw new Error("useAssistant needs an AssistantProvider above it");
  return value;
}

/** The same, or null where there's no main chat panel, such as the quick-ask window: parts shown
 *  in both leave out what only the panel can do (2026-11-29: the quick window crashed). */
export function useAssistantIfAny(): Assistant | null {
  return use(AssistantContext);
}

// Only remembers where the person left off in this browser. It's fine if it comes back empty.
function remembered(): { open: boolean; pinned: boolean; session: string | null } {
  const fresh = { open: false, pinned: false, session: null };
  try {
    return { ...fresh, ...JSON.parse(localStorage.getItem(appConfig.storageKeys.assistant) ?? "{}") };
  } catch {
    return fresh;
  }
}

export function AssistantProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [wanted, setWanted] = useState(false);
  const [returnTo, setReturnTo] = useState("/today");
  const lastPath = useRef(pathname);
  const keepOpen = useRef(false);
  // Automatic layout changes never overwrite the person's saved open/closed preference.
  const [temporarilyHidden, setTemporarilyHidden] = useState(() => needsRoom(pathname));
  const open = wanted && !temporarilyHidden;
  const setOpen = useCallback((next: boolean) => {
    setWanted(next);
    setTemporarilyHidden(false);
  }, []);
  // Make space on entry; restore on exit. Explicitly opening the panel always wins.
  useEffect(() => {
    if (pathname.startsWith("/agent/sessions/")) return;
    // Settings opens over the page (app/(app)/@modal), so it's never the page to go back to: the
    // full chat's Dock went to /settings, and closing it went back to the full chat (2026-12-02).
    if (OVERLAYS.some((overlay) => pathname === overlay || pathname.startsWith(`${overlay}/`))) return;
    setReturnTo(pathname);
    if (pathname !== lastPath.current) setTemporarilyHidden(needsRoom(pathname) && !keepOpen.current);
    keepOpen.current = false;
    lastPath.current = pathname;
  }, [pathname]);
  // Floating view is disabled; the panel is always attached to the right edge.
  const pinned = true;
  const [draftRevision, setDraftRevision] = useState(0);
  const [added, setAdded] = useState(0);
  const [session, setSession] = useState<string | null>(null);
  const create = useCreateSession();
  const { mutate } = create;
  const client = useQueryClient();
  const [starting, setStarting] = useState(false);
  const [startingTitle, setStartingTitle] = useState<string | null>(null);
  const [startingText, setStartingText] = useState<string | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const startLock = useRef(false);
  const toast = useToast();
  const { mutate: attach } = useAttach();

  // Saving waits until it's been read, or the empty start would overwrite what was there.
  const [restored, setRestored] = useState(false);
  useEffect(() => {
    const saved = remembered();
    setWanted(saved.open);
    setRestored(true);
    // Only the person's own chat comes back. The brief's or an agent's never opens by itself.
    const id = saved.session;
    if (!id) return;
    void query("session.get", { id }).then(
      (found) => { if (!isManagedSession(found.session)) setSession((current) => current ?? id); },
      () => undefined,
    );
  }, []);
  useEffect(() => {
    if (!restored) return;
    try {
      localStorage.setItem(appConfig.storageKeys.assistant, JSON.stringify({ open: wanted, pinned, session }));
    } catch {
      // A blocked store only means it opens fresh next time.
    }
  }, [wanted, pinned, session, restored]);

  const start = useCallback(
    ({ text, context, title, model, effort, agent, handOver, fromDraft }: Start) => {
      if (startLock.current) return;
      startLock.current = true;
      setStarting(true);
      setStartingTitle(title ?? null);
      setStartingText(text ?? null);
      setStartError(null);
      setSession(null);
      setOpen(true);
      const input = { ...(agent ? { agent } : {}), ...(context ? { context: context as CreateSession["context"] } : {}), ...(title ? { title } : {}), ...(model ? { model } : {}), ...(effort ? { effort } : {}), ...(handOver ? { hand_over: handOver } : {}) };
      mutate(input, {
        // The shell is already visible; fill it once the session and its context are ready.
        onSuccess: (row) => {
          if (text) leaveFirstMessage(row.id, text);
          if (fromDraft) clearChatDraft("new");
          void Promise.allSettled([
            client.prefetchQuery({ queryKey: ["session", row.id], queryFn: () => query("session.get", { id: row.id }) }),
            client.prefetchQuery({ queryKey: ["session-context", row.id], queryFn: () => query("session.context", { id: row.id }) }),
          ]).then(() => {
            setSession(row.id);
            if (pathname.startsWith("/agent/sessions/")) {
              setOpen(false);
              router.replace(`/agent/sessions/${row.id}?view=full`);
            }
            setStarting(false);
            startLock.current = false;
          });
        },
        onError: (error) => {
          setStarting(false);
          startLock.current = false;
          setStartError(error.message);
        },
      });
    },
    [client, mutate, setOpen, pathname, router],
  );
  const add = useCallback(
    (items: readonly Attached[]) => {
      if (!items.length) return;
      const page = /^\/agent\/sessions\/([^/]+)/.exec(pathname)?.[1];
      const show = () => { if (!page) setOpen(true); };
      const toNew = () => {
        const draft = { text: "", model: null, attached: [] as readonly Attached[], ...(getChatDraft("new") as object | undefined) };
        const both = [...draft.attached, ...items.filter((item) => !draft.attached.some((other) => other.ref === item.ref))];
        if (both.length > MOST_ATTACHED) toast({ title: t("chat.attach.full", { most: MOST_ATTACHED }), tone: "danger" });
        else setChatDraft("new", { ...draft, attached: both });
        setAdded((value) => value + 1);
        setStartError(null);
        setSession(null);
        setOpen(true);
      };
      const chat = page ? decodeURIComponent(page) : wanted ? session : null;
      if (!chat) return toNew();
      attach({ id: chat, refs: items.map((item) => item.ref) }, {
        onSuccess: () => { show(); setAdded((value) => value + 1); },
        onError: (error) => {
          // An agent's own run takes no questions, so they go to a new chat.
          if (error instanceof ApiRequestError && error.detail.code === "session.managed") return toNew();
          show();
          toast({ title: error.message, tone: "danger" });
        },
      });
    },
    [pathname, wanted, session, attach, setOpen, toast],
  );
  const value = useMemo<Assistant>(
    () => ({
      open,
      ready: restored,
      pinned,
      returnTo,
      draftRevision,
      added,
      session,
      starting,
      startingTitle,
      startingText,
      startError,
      setOpen,
      setPinned: () => undefined,
      openSession: (id) => {
        if (pathname.startsWith("/agent/sessions/")) { keepOpen.current = true; router.push(returnTo); }
        setSession(id);
        setOpen(true);
      },
      openDraft: () => {
        if (pathname.startsWith("/agent/sessions/")) { keepOpen.current = true; router.push(returnTo); }
        setSession(null);
        setOpen(true);
      },
      newChat: (inPanel = true) => {
        clearChatDraft("new");
        setDraftRevision((value) => value + 1);
        setStartError(null);
        if (!inPanel) return;
        setSession(null);
        setOpen(true);
      },
      leave: (id) => setSession((current) => (current === id ? null : current)),
      fill: (id, text) => {
        // A new chat keeps its draft with its model and files; an open chat keeps only words.
        setChatDraft(id, id === "new" ? { text, model: null, attached: [] } : text);
        setDraftRevision((value) => value + 1);
      },
      talkTo: (handle) => {
        setChatDraft("new", { text: `@${handle} `, model: null, attached: [] });
        setDraftRevision((value) => value + 1);
        setSession(null);
        setStartError(null);
        setOpen(true);
      },
      start,
      add,
    }),
    [open, restored, setOpen, pinned, returnTo, draftRevision, added, pathname, router, session, starting, startingTitle, startingText, startError, start, add],
  );
  return <AssistantContext value={value}>{children}</AssistantContext>;
}

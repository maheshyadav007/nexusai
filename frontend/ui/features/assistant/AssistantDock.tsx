"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import light from "@/ui/theme/themes/nexus-light.json";
import { useChatChoice, useChatDraft, useSaveChatChoice, useSessions, useUnreadAnswers } from "@/ui/client/sessions";
import { useWaitingCount } from "@/ui/client/work";
import { useLeadName } from "@/ui/client/home";
import { Icon } from "@/ui/icons";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { AttentionCount } from "@/ui/primitives/AttentionCount";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Presence, readSpace, RiseButton, Room, SlidePanel, Swap } from "@/ui/primitives/Motion";
import { NewMark } from "@/ui/primitives/NewMark";
import { Pressable } from "@/ui/primitives/Pressable";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { t, tn } from "@/ui/strings";
import { useAssistant } from "./AssistantProvider";
import { AttachedChips, AttachMenu, ModelPicker, useAttachedReading, type Attached, type ModelChoice } from "./ChatControls";
import { ChatViewActions } from "./ChatViewActions";
import { ConversationSwitcher } from "./ConversationSwitcher";
import { Composer } from "./Composer";
import { SessionChat } from "./SessionChat";

const MAIL_AGENT = "mail-agent";

export function NewChat() {
  const assistant = useAssistant();
  const lead = useLeadName();
  const [draft, setDraft] = useChatDraft<{ text: string; model: string | null; attached: readonly Attached[] }>("new", { text: assistant.startError ? assistant.startingText ?? "" : "", model: null, attached: [] });
  const { text, attached } = draft;
  // A new chat starts on the model and thinking level last picked in any chat (2026-12-09).
  const { model, effort } = useChatChoice().data ?? { model: null, effort: null };
  const saveChoice = useSaveChatChoice();
  const setText = (text: string) => setDraft((current) => ({ ...current, text }));
  const setChoice = (choice: ModelChoice) => saveChoice.mutate(choice);
  const setAttached = (attached: readonly Attached[]) => setDraft((current) => ({ ...current, attached }));
  const reading = useAttachedReading(attached);
  const attach = (items: readonly Attached[]) => setDraft((current) => ({ ...current, attached: [...current.attached, ...items.filter((item) => !current.attached.some((other) => other.ref === item.ref))] }));
  const send = (words: string) => {
    if (words.trim() && !reading.size && !assistant.starting) assistant.start({ text: words.trim(), title: words.trim().slice(0, TITLE_LENGTH), model, effort, context: attached.map((item) => item.ref) });
  };
  return (
    <div className="flex min-h-0 flex-1 flex-col justify-end gap-3 p-3">
      <AttachedChips items={attached} reading={reading} onRemove={(ref) => setAttached(attached.filter((item) => item.ref !== ref))} />
      <Composer
        value={text}
        onChange={setText}
        onSubmit={() => send(text)}
        placeholder={t("sessions.prompt.placeholder", { agent: lead })}
        label={t("sessions.prompt")}
        busy={assistant.starting}
        holdSend={reading.size > 0}
        autoFocus
        onPoint={attach}
        leading={<AttachMenu onAttach={attach} />}
        trailing={<ModelPicker value={{ model, effort }} onChange={setChoice} />}
      />
    </div>
  );
}

const TITLE_LENGTH = 60;

// Mail and search already have three columns (sidebar, list, reader): there the chat covers the
// reader instead of squeezing in a fourth (SH-6). Elsewhere it sits beside the page.
const coversPage = (pathname: string) => /^\/(mail|search)(\/|$)/.test(pathname);

const GAP = readSpace(light.space["4"]);
// The pinned chat, like the page, runs to the window's right and bottom edges (2026-12-01); only its
// top left corner is rounded. The top bar's height places it.
const SHEET_RADIUS = readSpace(light.radius.sheet);
const TOP_BAR = readSpace(light.layout.topbar);
// Retained for a future floating presentation; no control enables it today.
const FLOATING_VIEW_ENABLED = false;
const FLOATING_HEIGHT = readSpace(light.layout.dockHeight);
const SMALL_SCREEN = readSpace(light.layout.page);

function useWindowSize() {
  const [size, setSize] = useState({ width: 0, height: 0, caption: 0, pageTop: 0 });
  useEffect(() => {
    // Where the page starts: under the top bar, or right under the desktop caption on Windows,
    // where the top bar's contents sit in the caption (it was always the caption plus a top bar's
    // height there, a gap of 56px; found 2026-11-29). The page's own box says, whichever it is.
    const measure = () => {
      const caption = document.querySelector(".desktop-caption")?.getBoundingClientRect().bottom ?? 0;
      const main = document.getElementById("main")?.getBoundingClientRect().top;
      setSize({ width: window.innerWidth, height: window.innerHeight, caption, pageTop: main ?? caption + TOP_BAR });
    };
    measure();
    window.addEventListener("resize", measure);
    // The top bar moves into the caption a moment after the page opens, which resizes the page.
    const main = document.getElementById("main");
    const watch = main ? new ResizeObserver(measure) : null;
    if (main) watch?.observe(main);
    return () => {
      window.removeEventListener("resize", measure);
      watch?.disconnect();
    };
  }, []);
  return size;
}

function Panel() {
  const assistant = useAssistant();
  const { width, height, pageTop } = useWindowSize();
  // Only one panel ever exists, so pinning moves it instead of restarting the conversation.
  // Out from the edge it sits against that edge, so the pointer that called it is already on it.
  const attached = !FLOATING_VIEW_ENABLED || (assistant.pinned && width >= SMALL_SCREEN);
  // With room beside the page, the chat and the page are one sheet split by a line; on a small
  // screen it lies over the page as a sheet of its own.
  const covers = coversPage(usePathname());
  const joined = attached && width >= SMALL_SCREEN && !covers;
  // Attached, it starts where the page starts, under the top bar.
  const place = attached ? { top: pageTop, right: 0, bottom: 0, borderRadius: `${SHEET_RADIUS}px 0 0 0` } : { top: Math.max(GAP, height - GAP - FLOATING_HEIGHT), right: GAP, bottom: GAP, borderRadius: GAP - 2 };
  return (
    <SlidePanel
      attached={attached}
      place={place}
      aria-label={t("chat.title")}
      data-testid="assistant-dock"
      data-pinned={assistant.pinned && attached}
      data-sheet-joined={joined}
      className={`assistant-panel !fixed z-dock flex w-dock max-w-full flex-col overflow-hidden ${attached ? `sheet${joined ? " sheet-joined" : covers ? " shadow-overlay" : ""}` : "border border-line-subtle bg-surface-page shadow-overlay"}`}
      // Esc puts the chat away, unless something inside used it first (the / list, a menu).
      onKeyDown={(event: React.KeyboardEvent) => { if (event.key === "Escape" && !event.defaultPrevented) assistant.setOpen(false); }}
    >
      <header className="flex h-topbar shrink-0 items-center gap-1 px-2">
        <div className="min-w-0 flex-1">
          <ConversationSwitcher />
        </div>
        <ChatViewActions session={assistant.session} />
      </header>
      <div key={assistant.session ?? "new"} className="flex min-h-0 flex-1 animate-fade flex-col">{assistant.starting ? (
        <div aria-busy className="flex flex-col gap-3 p-4">
          <p role="status" className="flex items-center gap-2 text-md text-ink-muted"><Icon name="loading" className="h-4 w-4 animate-spin motion-reduce:animate-none" />{t("generation.opening")}</p>
          {assistant.startingTitle ? <p className="text-md text-ink-primary">{assistant.startingTitle}</p> : null}
          <Skeleton className="h-4 w-3/4" /><Skeleton className="h-4 w-1/2" />
        </div>
      ) : assistant.session ? <SessionChat id={assistant.session} /> : <><NewChat key={assistant.draftRevision} />{assistant.startError ? <div className="p-3"><ErrorState title={t("sessions.failed")} description={assistant.startError} /></div> : null}</>}</div>
    </SlidePanel>
  );
}

/** Makes room beside the page for the pinned chat, moving with it as it slides in. */
export function AssistantRoom() {
  const assistant = useAssistant();
  const pathname = usePathname();
  const { width } = useWindowSize();
  const threeColumns = coversPage(pathname);
  const showing = assistant.open && width >= SMALL_SCREEN && !pathname.startsWith("/agent/sessions/") && !threeColumns;
  // The panel's width and the gap after it, so the page and the panel sit a sheet's gap apart.
  return <Room width={showing ? `${readSpace(light.layout.dock)}px` : null} />;
}

/** The chat, from anywhere in the app. It tucks into a small pill when it isn't needed. */
export function AssistantDock() {
  const lead = useLeadName();
  const assistant = useAssistant();
  const pathname = usePathname();
  const view = useSearchParams().get("view");
  const sessions = useSessions("");
  const waiting = useWaitingCount();
  const running = sessions.data?.running ?? 0;
  // A chat waiting on the person, such as the first meeting, is what the pill opens.
  const waitingChat = (sessions.data?.sessions ?? []).find((row) => row.status === "waiting" && row.id !== MAIL_AGENT);
  // Answers the person hasn't seen; the pill opens the newest when nothing waits on them.
  const fresh = useUnreadAnswers().data?.items ?? [];
  const opens = waitingChat?.id ?? fresh[0]?.session;
  // The session page already is this conversation, and two live views of one chat would fight.
  // Sorting is one focused step, and the pill would sit on its "Sort my mail" button. Each room on
  // Messages already has the lead agent in it, and the pill would sit on its message box (2026-12-08).
  // The Senders half of the Folders page is that same sorting.
  if (pathname.startsWith("/agent/sessions/") || pathname === "/mail/sort" || (pathname === "/mail/folders" && view === "senders") || pathname === "/messages") return null;
  return (
    <Presence>
      {assistant.open ? (
        <Panel key="panel" />
      ) : (
        // Put away, the chat is a small pill in the corner again (2026-12-05: the bar under every page
        // was too much). It opens the panel, at the chat that waits on the person if any.
        <RiseButton key="pill" onClick={() => (opens ? assistant.openSession(opens) : assistant.setOpen(true))} data-testid="assistant-pill" className="assistant-pill ai-glow focus-ring fixed bottom-4 right-4 z-dock flex items-center gap-2 rounded-full px-4 py-2 text-md font-medium text-ink-primary shadow-overlay">
          <Icon name="chat" />
          {t("chat.pill", { agent: lead })}
          {fresh.length ? (
            <>
              <NewMark count={fresh.length} chip />
              <span className="sr-only">{t("chat.newCount", { count: fresh.length })}</span>
            </>
          ) : null}
          {waiting ? (
            <>
              <Swap value={waiting}><AttentionCount value={waiting} /></Swap>
              <span className="sr-only">{tn("chat.waitingCount", waiting)}</span>
            </>
          ) : running && !fresh.length ? (
            <StatusDot tone="running" />
          ) : null}
        </RiseButton>
      )}
    </Presence>
  );
}

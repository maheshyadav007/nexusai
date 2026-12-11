// What one live event does outside the notification list: a sound, a pop-up, both or nothing.

// News, not asks. Must match NEWS_KINDS in backend modules/notifications/module.py (a test checks).
export const NEWS_KINDS: readonly string[] = ["agent", "interview", "mail", "routine", "usage"];

const MAIL_AGENT = "mail-agent";

type LiveEvent = { type: string; payload: Record<string, unknown> };

/** The kind a person switches on or off in Settings (sound and pop-up together). Most events aren't one. */
export function kindOf(event: LiveEvent): string | null {
  if (event.type === "notification.added") {
    const kind = String(event.payload.kind);
    if (kind === "urgent-mail") return "urgent-mail";
    if (kind === "reminder" || kind === "overdue") return "reminder";
    return NEWS_KINDS.includes(kind) ? null : "needs-you";
  }
  if (event.type === "approval.changed" && event.payload.status === "pending") return "needs-you";
  if (event.type === "channel.posted" && event.payload.kind === "ask") return "needs-you";
  // The Mail agent finishes every email, so only chats a person is waiting on count.
  if (event.type === "session.changed" && event.payload.status === "done" && event.payload.id !== MAIL_AGENT) return "agent-finished";
  return null;
}

export type Pop = { title: string; body: string; link: string };
export type Alert = { sound: boolean; pop: Pop | null };
export type AlertState = { muted: boolean; off: readonly string[]; hushed: boolean; inFront: boolean; finished: string };

/** NT-1: a pop-up for what needs the person and a finished chat, only while the app isn't in front.
 *  NT-5: quiet hours hold back everything but urgent mail. A kind switched off is silent and hidden. */
export function alertFor(event: LiveEvent, state: AlertState): Alert | null {
  const kind = kindOf(event);
  if (!kind || state.off.includes(kind)) return null;
  if (state.hushed && kind !== "urgent-mail") return null;
  const sound = !state.muted;
  if (state.inFront) return { sound, pop: null };
  if (event.type === "notification.added") {
    return { sound, pop: { title: String(event.payload.title ?? ""), body: String(event.payload.detail ?? ""), link: typeof event.payload.link === "string" ? event.payload.link : "/today" } };
  }
  if (kind === "agent-finished") return { sound, pop: { title: state.finished, body: "", link: `/agent/sessions/${String(event.payload.id)}` } };
  return { sound, pop: null };
}

const toMinutes = (time: string) => {
  const [hours, minutes] = time.split(":").map(Number);
  return (hours ?? 0) * 60 + (minutes ?? 0);
};

/** A window like 22:00 to 07:00 runs across midnight. */
export function isQuiet(start: string, end: string, now: Date): boolean {
  const at = now.getHours() * 60 + now.getMinutes();
  const from = toMinutes(start);
  const to = toMinutes(end);
  return from <= to ? at >= from && at < to : at >= from || at < to;
}

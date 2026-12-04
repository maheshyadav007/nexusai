"use client";

import { useAgentName, useToday } from "@/ui/client/work";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { Pressable } from "@/ui/primitives/Pressable";
import { TextLink } from "@/ui/primitives/TextLink";
import { NotificationCenter } from "@/ui/shell/NotificationCenter";
import { t, tn } from "@/ui/strings";
import { useChangedMatters } from "./matters/BriefTab";
import { matterHref } from "./matters/parts";

const MAIL_AGENT = "mail-agent";

/** What came in since the person last looked. It's news, so it lives with the notifications, not
 *  beside Today's title (2026-12 look). */
export function SinceYouLooked() {
  const mailAgent = useAgentName()("mail");
  const today = useToday();
  const assistant = useAssistant();
  const since = today.data?.since_last_look;
  const changed = useChangedMatters().size;
  if (!since?.mail && !since?.judged && !changed) return null;
  return (
    <section aria-label={t("today.since")} data-testid="since-last-look" className="flex flex-col gap-1 border-b border-line-subtle pb-3">
      <h2 className="text-md font-medium text-ink-primary">{t("today.since")}</h2>
      {since?.mail || since?.judged ? <p className="text-md tabular-nums text-ink-secondary">{t("today.since.counts", { mail: since.mail ?? 0, important: since.important ?? 0, filed: since.filed ?? 0 })}</p> : null}
      {since?.proposed ? <p className="text-md tabular-nums text-ink-secondary">{tn("today.since.proposed", since.proposed, { agent: mailAgent })}</p> : null}
      {changed ? <TextLink href={matterHref()} data-testid="since-changed" className="self-start text-md">{tn("today.since.changed", changed)}</TextLink> : null}
      <Pressable onClick={() => assistant.openSession(MAIL_AGENT)} className="self-start rounded-sm text-sm text-ink-secondary underline underline-offset-2 hover:text-ink-primary">{t("today.since.open", { agent: mailAgent })}</Pressable>
    </section>
  );
}

/** The bell, with what came in since the last look at the top and its dot while there's any. */
export function TodayNotifications() {
  const since = useToday().data?.since_last_look;
  const changed = useChangedMatters().size;
  const news = Boolean(since?.mail || since?.judged || changed);
  return <NotificationCenter extra={<SinceYouLooked />} news={news} />;
}

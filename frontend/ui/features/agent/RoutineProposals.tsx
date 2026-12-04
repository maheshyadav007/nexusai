"use client";

import type { RoutineRow } from "@/ui/client/contracts.generated";
import { useRelativeTime } from "@/ui/client/format";
import { useKeepRoutine, useRemoveRoutine, useRoutineProposals } from "@/ui/client/work";
import { desktopApi } from "@/ui/client/desktop";
import { useAssistantIfAny } from "@/ui/features/assistant/AssistantProvider";
import { fullChatPath } from "@/ui/features/assistant/newChat";
import { Button } from "@/ui/primitives/Button";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";
import { RoutineFacts, runTone } from "./RoutineParts";

/** One proposal: when it runs, how, where the result goes, what the try showed, and Keep it /
 *  Change / No thanks. Nothing runs until Keep it (SKILLS_AND_ROUTINES_PLAN §4.3). */
function ProposalCard({ routine, session }: { routine: RoutineRow; session: string }) {
  const keep = useKeepRoutine();
  const remove = useRemoveRoutine();
  // Quick ask has no chat panel to fill (2026-12-05: needing one there crashed the box), so Change opens the chat in the app.
  const assistant = useAssistantIfAny();
  const relative = useRelativeTime();
  const trial = routine.trial;
  const kept = routine.status === "kept";
  return (
    <section data-testid="routine-proposal" aria-label={routine.name} className="flex flex-col gap-3 rounded-lg border border-line-subtle bg-surface-raised p-5">
      <div className="flex flex-col gap-1">
        <p className="text-lg font-medium text-ink-primary">{kept ? <TextLink href={`/agent/schedules/${routine.id}`}>{routine.name}</TextLink> : routine.name}</p>
        <p className="text-md text-ink-secondary">{routine.trigger}</p>
      </div>
      <RoutineFacts routine={routine} />
      <div className="flex flex-col gap-2 border-t border-line-subtle pt-3">
        {trial?.result ? (
          <p className="flex items-start gap-2 text-md text-ink-primary">
            <span className="pt-2"><StatusDot tone={runTone(trial)} /></span>
            <span>{t("routine.card.tried", { summary: trial.summary ?? "" })}</span>
          </p>
        ) : (
          <p className="text-md text-ink-muted">{t("routine.card.trying")}</p>
        )}
      </div>
      {kept ? (
        <p className="text-md text-ink-secondary">{routine.next_run ? t("routine.card.kept", { when: relative(routine.next_run) }) : t("routine.card.keptOn")}</p>
      ) : (
        <>
          <p className="text-sm text-ink-muted">{t("routine.card.safe")}</p>
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" loading={keep.isPending} onClick={() => keep.mutate(routine.id)}>{t("routine.card.keep")}</Button>
            <Button onClick={() => { if (assistant) assistant.fill(session, t("routine.change.prompt", { name: routine.name })); else void desktopApi()?.quick?.("open-in-app", fullChatPath(session)); }}>{t("routine.card.change")}</Button>
            <Button variant="quiet" loading={remove.isPending} onClick={() => remove.mutate(routine.id)}>{t("routine.card.decline")}</Button>
          </div>
        </>
      )}
    </section>
  );
}

/** The routines proposed from this chat, as cards under its messages. */
export function RoutineProposals({ session }: { session: string }) {
  const proposals = useRoutineProposals(session);
  const rows = proposals.data?.routines ?? [];
  if (!rows.length) return null;
  return (
    <div className="flex flex-col gap-3">
      {rows.map((routine) => <ProposalCard key={routine.id} routine={routine} session={session} />)}
    </div>
  );
}

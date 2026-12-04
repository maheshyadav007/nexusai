"use client";

import { useState } from "react";
import { useAgentName, usePreferences, useRestorePreference, useSavePreference } from "@/ui/client/work";
import { useLeadName } from "@/ui/client/home";
import { MarkLine } from "@/ui/primitives/Divider";
import { Pressable } from "@/ui/primitives/Pressable";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";
import { isFinished, type ToolPart } from "./parts";
import { asSave, savedPreference } from "./preference";

const LINK = "focus-ring rounded-sm text-accent-default underline underline-offset-2 transition-colors duration-fast hover:text-accent-hover disabled:opacity-60";

/** Who an instruction is for, in the words the line uses: "for your brief", "for Posty". */
function useForWhom() {
  const lead = useLeadName();
  const name = useAgentName();
  return (to: unknown) =>
    to === "brief" ? t("saved.who.brief") : to === "lead" ? t("saved.who.agent", { agent: lead }) : to === "mail" ? t("saved.who.agent", { agent: name("mail") }) : t("saved.who.everyone");
}

/** The thin line after "from now on…": what was saved and for whom, with Undo and See all. An
 * instruction an agent only suggests waits here with Keep and No thanks. */
export function PreferenceLine({ part }: { part: ToolPart }) {
  const saved = savedPreference(part.output);
  const preferences = usePreferences();
  const save = useSavePreference();
  const restore = useRestorePreference();
  const forWhom = useForWhom();
  const [undone, setUndone] = useState(false);
  if (!isFinished(part) || !saved) return null;
  const input = part.input ?? {};
  const item = preferences.data?.preferences.find((row) => row.id === saved.id);
  const instruction = item?.instruction ?? String(input.instruction ?? "");
  const busy = save.isPending || restore.isPending;
  const who = forWhom(input.applies_to);
  const seeAll = <TextLink href="/backoffice?section=agents">{t("saved.seeAll")}</TextLink>;
  const dot = <span aria-hidden className="text-ink-muted">·</span>;
  // An edit of an earlier instruction goes back to its last version; a new one stops applying.
  const undo = () => {
    if (!item) return;
    const done = { onSuccess: () => setUndone(true) };
    if (typeof input.replaces === "number" && item.revision > 1) restore.mutate({ id: item.id, revision: item.revision, restore_revision: item.revision - 1 }, done);
    else save.mutate(asSave(item, "retired"), done);
  };
  if (saved.suggested && item?.status === "proposed") {
    return (
      <MarkLine
        icon="thinking"
        label={t("saved.suggested", { who })}
        detail={`“${instruction}”`}
        end={
          <span className="flex shrink-0 items-center gap-2">
            {dot}
            <Pressable disabled={busy} onClick={() => save.mutate(asSave(item, "active"))} className={LINK}>{t("saved.keep")}</Pressable>
            {dot}
            <Pressable disabled={busy} onClick={() => save.mutate(asSave(item, "declined"))} className={LINK}>{t("saved.noThanks")}</Pressable>
          </span>
        }
      />
    );
  }
  if (saved.suggested) {
    const kept = item?.status === "active";
    return <MarkLine icon={kept ? "check" : "close"} tone={kept ? "done" : "muted"} label={t(kept ? "saved.kept" : "saved.notKept", { who })} detail={`“${instruction}”`} end={<span className="flex shrink-0 items-center gap-2">{dot}{seeAll}</span>} />;
  }
  if (undone || item?.status === "retired") return <MarkLine icon="retry" label={t("saved.undone", { who })} detail={`“${instruction}”`} end={<span className="flex shrink-0 items-center gap-2">{dot}{seeAll}</span>} />;
  return (
    <MarkLine
      icon="check"
      tone="done"
      label={t("saved.saved", { who })}
      detail={`“${instruction}”`}
      end={
        <span className="flex shrink-0 items-center gap-2">
          {dot}
          <Pressable disabled={busy || !item} onClick={undo} className={LINK}>{t("saved.undo")}</Pressable>
          {dot}
          {seeAll}
        </span>
      }
    />
  );
}

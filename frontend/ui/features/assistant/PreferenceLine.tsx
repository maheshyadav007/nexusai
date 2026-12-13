"use client";

import { useState } from "react";
import { useAgentName, useMemory, useResolveMemory, useRestoreMemory, useSaveMemory } from "@/ui/client/work";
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
    to === "daily-prep" ? t("saved.who.brief") : to === "session" ? t("saved.who.agent", { agent: lead }) : to === "mail" ? t("saved.who.agent", { agent: name("mail") }) : t("saved.who.everyone");
}

/** The thin line after "from now on…": what was saved and for whom, with Undo and See all. An
 * instruction an agent only suggests waits here with Keep and No thanks. */
export function PreferenceLine({ part }: { part: ToolPart }) {
  const saved = savedPreference(part.output);
  const memory = useMemory();
  const save = useSaveMemory();
  const resolve = useResolveMemory();
  const restore = useRestoreMemory();
  const forWhom = useForWhom();
  const [undone, setUndone] = useState(false);
  if (!isFinished(part) || !saved) return null;
  const input = part.input ?? {};
  const item = memory.data?.rows.find((row) => row.id === saved.id);
  const instruction = item?.text ?? String(input.text ?? "");
  const busy = save.isPending || resolve.isPending || restore.isPending;
  const who = forWhom(item?.agent ?? (input.scope as { agent?: string } | undefined)?.agent);
  const agent = item?.agent ?? (input.scope as { agent?: string } | undefined)?.agent;
  const seeAll = <TextLink href={agent && agent !== "all" ? `/agent/memory?agent=${encodeURIComponent(agent)}` : "/agent/memory"}>{t("saved.seeAll")}</TextLink>;
  const dot = <span aria-hidden className="text-ink-muted">·</span>;
  // An edit of an earlier instruction goes back to its last version; a new one stops applying.
  const undo = () => {
    if (!item) return;
    const done = { onSuccess: () => setUndone(true) };
    if (typeof input.replaces === "number" && item.version > 1) restore.mutate({ id: item.id, version: item.version, to_version: item.version - 1 }, done);
    else save.mutate(asSave(item, "declined"), done);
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
            <Pressable disabled={busy} onClick={() => resolve.mutate({ id: item.id, answer: "yes" })} className={LINK}>{t("saved.keep")}</Pressable>
            {dot}
            <Pressable disabled={busy} onClick={() => resolve.mutate({ id: item.id, answer: "no" })} className={LINK}>{t("saved.noThanks")}</Pressable>
          </span>
        }
      />
    );
  }
  if (saved.suggested) {
    const kept = item?.status === "active";
    return <MarkLine icon={kept ? "check" : "close"} tone={kept ? "done" : "muted"} label={t(kept ? "saved.kept" : "saved.notKept", { who })} detail={`“${instruction}”`} end={<span className="flex shrink-0 items-center gap-2">{dot}{seeAll}</span>} />;
  }
  if (undone || item?.status === "declined") return <MarkLine icon="retry" label={t("saved.undone", { who })} detail={`“${instruction}”`} end={<span className="flex shrink-0 items-center gap-2">{dot}{seeAll}</span>} />;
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

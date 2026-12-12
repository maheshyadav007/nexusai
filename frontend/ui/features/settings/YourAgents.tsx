"use client";

import { useState } from "react";
import type { MemoryRow } from "@/ui/client/contracts.generated";
import { useShortDate } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { useAgentName, useMemory, useResolveMemory, useSaveMemory } from "@/ui/client/work";
import { Button } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input } from "@/ui/primitives/Input";
import { Menu } from "@/ui/primitives/Menu";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import { PreferenceEditor, PreferenceHistory } from "@/ui/features/agent/Preferences";
import { AGENT_OF, asSave, groupOf, isListed, type Group } from "@/ui/features/assistant/preference";

const GROUPS: readonly Group[] = ["all", "lead", "mail", "brief"];

/** Where an instruction came from, and when. */
function Said({ item }: { item: MemoryRow }) {
  const day = useShortDate();
  const from = item.status === "proposed" ? t("agents.said.suggested") : (item.evidence?.length ?? 0) ? t("agents.said.chat") : t("agents.said.here");
  const scope = (item.who ?? []).map((sender) => t("agents.scope.sender", { sender }));
  return <p className="text-sm text-ink-muted">{[from, ...scope, day(item.updated)].filter(Boolean).join(" · ")}</p>;
}

function Row({ item }: { item: MemoryRow }) {
  const save = useSaveMemory();
  const resolve = useResolveMemory();
  const toast = useToast();
  const [open, setOpen] = useState<"edit" | "history" | null>(null);
  const remove = () =>
    save.mutate(asSave(item, "declined"), {
      onSuccess: (now) => toast({ title: t("agents.removed"), action: { label: t("agents.undo"), run: () => save.mutate(asSave(now, "active")) } }),
    });
  return (
    <li data-testid="instruction" className="flex flex-col gap-2 border-t border-line-subtle py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <p className="whitespace-pre-wrap break-words text-md text-ink-primary">{item.text}</p>
          <Said item={item} />
        </div>
        {item.status === "proposed" ? (
          <span className="flex shrink-0 items-center gap-1">
            <Button variant="quiet" loading={resolve.isPending} onClick={() => resolve.mutate({ id: item.id, answer: "yes" })}>{t("saved.keep")}</Button>
            <Button variant="quiet" disabled={resolve.isPending} onClick={() => resolve.mutate({ id: item.id, answer: "no" })}>{t("saved.noThanks")}</Button>
          </span>
        ) : (
          <Menu
            label={t("agents.more")}
            trigger={<IconButton icon="more" label={t("agents.more")} className="shrink-0 p-1" />}
            items={[
              { id: "edit", label: t("agents.edit"), icon: "edit", onSelect: () => setOpen(open === "edit" ? null : "edit") },
              { id: "history", label: t("agents.history"), icon: "time", onSelect: () => setOpen(open === "history" ? null : "history") },
              { id: "remove", label: t("agents.remove"), icon: "trash", divider: true, onSelect: remove },
            ]}
          />
        )}
      </div>
      {save.isError || resolve.isError ? <ErrorState title={t("agents.failed")} description={(save.error ?? resolve.error)?.message} /> : null}
      {open === "edit" ? <PreferenceEditor item={item} onSaved={() => setOpen(null)} /> : null}
      {open === "history" ? <PreferenceHistory item={item} /> : null}
    </li>
  );
}

/** One box per agent: type an instruction, press Enter, and it applies from the next run. */
function AddBox({ agent, placeholder }: { agent: string; placeholder: string }) {
  const save = useSaveMemory();
  const [text, setText] = useState("");
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (text.trim()) save.mutate({ agent, text: text.trim(), kind: "instruction", status: "active" }, { onSuccess: () => setText("") });
      }}
    >
      <Input aria-label={placeholder} placeholder={placeholder} value={text} disabled={save.isPending} onChange={(event) => setText(event.target.value)} />
      {save.isError ? <ErrorState title={t("agents.failed")} description={save.error.message} /> : null}
    </form>
  );
}

/** Settings › Your agents: every instruction, grouped by who it's for. A view of the one place
 * instructions are kept (docs/INTELLIGENCE_LAYER.md §5), not another place to store them. */
export function YourAgents() {
  const memory = useMemory();
  const lead = useLeadName();
  const name = useAgentName();
  if (memory.isPending) return <Skeleton className="h-7 w-full" />;
  if (memory.isError) return <ErrorState title={t("agents.failed")} onRetry={() => void memory.refetch()} />;
  const listed = memory.data.rows.filter(isListed);
  const mail = name("mail");
  const heading: Record<Group, { title: string; about: string; add: string }> = {
    all: { title: t("agents.group.everyone"), about: t("agents.group.everyone.about"), add: t("agents.add.everyone") },
    lead: { title: lead, about: t("agents.group.lead.about"), add: t("agents.add.agent", { agent: lead }) },
    mail: { title: mail, about: t("agents.group.mail.about"), add: t("agents.add.agent", { agent: mail }) },
    brief: { title: t("agents.group.brief"), about: t("agents.group.brief.about"), add: t("agents.add.brief") },
  };
  return (
    <div data-testid="your-agents" className="flex flex-col gap-4">
      <p className="text-md text-ink-secondary">{t("agents.intro")}</p>
      {GROUPS.map((group) => {
        // Suggestions wait at the top of their agent's list.
        const rows = listed.filter((item) => groupOf(item.agent) === group).sort((a, b) => Number(b.status === "proposed") - Number(a.status === "proposed"));
        return (
          <Card key={group} title={heading[group].title} description={heading[group].about}>
            <ul aria-label={heading[group].title} className="flex flex-col">
              {rows.map((item) => <Row key={`${item.id}-${item.version}`} item={item} />)}
            </ul>
            <div className={rows.length ? "pt-3" : ""}>
              <AddBox agent={AGENT_OF[group]} placeholder={heading[group].add} />
            </div>
          </Card>
        );
      })}
    </div>
  );
}

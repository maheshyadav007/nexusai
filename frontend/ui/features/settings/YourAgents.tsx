"use client";

import { useState } from "react";
import type { Preference, SavePreference } from "@/ui/client/contracts.generated";
import { useShortDate } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { useAgentName, usePreferences, useSavePreference } from "@/ui/client/work";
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
import { asSave, groupOf, isListed, type Group } from "@/ui/features/assistant/preference";

const GROUPS: readonly Group[] = ["all", "lead", "mail", "brief"];

/** Where an instruction came from, and when. */
function Said({ item }: { item: Preference }) {
  const day = useShortDate();
  const from = item.status === "proposed" ? t("agents.said.suggested") : (item.evidence?.length ?? 0) ? t("agents.said.chat") : t("agents.said.here");
  const scope = [item.sender ? t("agents.scope.sender", { sender: item.sender }) : "", item.topic ? t("agents.scope.topic", { topic: item.topic }) : ""];
  return <p className="text-sm text-ink-muted">{[from, ...scope, day(item.updated)].filter(Boolean).join(" · ")}</p>;
}

function Row({ item }: { item: Preference }) {
  const save = useSavePreference();
  const toast = useToast();
  const [open, setOpen] = useState<"edit" | "history" | null>(null);
  const remove = () =>
    save.mutate(asSave(item, "retired"), {
      onSuccess: (list) => {
        const now = list.preferences.find((row) => row.id === item.id);
        toast({ title: t("agents.removed"), ...(now ? { action: { label: t("agents.undo"), run: () => save.mutate(asSave(now, "active")) } } : {}) });
      },
    });
  return (
    <li data-testid="instruction" className="flex flex-col gap-2 border-t border-line-subtle py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <p className="whitespace-pre-wrap break-words text-md text-ink-primary">{item.instruction}</p>
          <Said item={item} />
        </div>
        {item.status === "proposed" ? (
          <span className="flex shrink-0 items-center gap-1">
            <Button variant="quiet" loading={save.isPending} onClick={() => save.mutate(asSave(item, "active"))}>{t("saved.keep")}</Button>
            <Button variant="quiet" disabled={save.isPending} onClick={() => save.mutate(asSave(item, "declined"))}>{t("saved.noThanks")}</Button>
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
      {save.isError ? <ErrorState title={t("agents.failed")} description={save.error.message} /> : null}
      {open === "edit" ? <PreferenceEditor item={item} onSaved={() => setOpen(null)} /> : null}
      {open === "history" ? <PreferenceHistory item={item} /> : null}
    </li>
  );
}

/** One box per agent: type an instruction, press Enter, and it applies from the next run. */
function AddBox({ purpose, placeholder }: { purpose: SavePreference["purpose"]; placeholder: string }) {
  const save = useSavePreference();
  const [text, setText] = useState("");
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (text.trim()) save.mutate({ purpose, instruction: text.trim(), status: "active", evidence: [] }, { onSuccess: () => setText("") });
      }}
    >
      <Input aria-label={placeholder} placeholder={placeholder} value={text} disabled={save.isPending} onChange={(event) => setText(event.target.value)} />
      {save.isError ? <ErrorState title={t("agents.failed")} description={save.error.message} /> : null}
    </form>
  );
}

/** Settings › Your agents: every instruction, grouped by who it's for. A view of the one place
 * instructions are kept (docs/PREFERENCES_PLAN.md §5), not another place to store them. */
export function YourAgents() {
  const preferences = usePreferences();
  const lead = useLeadName();
  const name = useAgentName();
  if (preferences.isPending) return <Skeleton className="h-24 w-full" />;
  if (preferences.isError) return <ErrorState title={t("agents.failed")} onRetry={() => void preferences.refetch()} />;
  const listed = preferences.data.preferences.filter(isListed);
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
        const rows = listed.filter((item) => groupOf(item.purpose) === group).sort((a, b) => Number(b.status === "proposed") - Number(a.status === "proposed"));
        return (
          <Card key={group} title={heading[group].title} description={heading[group].about}>
            <ul aria-label={heading[group].title} className="flex flex-col">
              {rows.map((item) => <Row key={`${item.id}-${item.revision}`} item={item} />)}
            </ul>
            <div className={rows.length ? "pt-3" : ""}>
              <AddBox purpose={group} placeholder={heading[group].add} />
            </div>
          </Card>
        );
      })}
    </div>
  );
}

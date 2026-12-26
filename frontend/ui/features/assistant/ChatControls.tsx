"use client";

import { useProviders } from "@/ui/client/models";
import { Icon } from "@/ui/icons";
import { Pressable, RowButton } from "@/ui/primitives/Pressable";
import { Popover } from "@/ui/primitives/Popover";
import { Segmented } from "@/ui/primitives/Segmented";
import { t, type StringKey } from "@/ui/strings";

/** A chat's model and how much it thinks. Empty means the default. */
export interface ModelChoice {
  model: string | null;
  effort: string | null;
}

const PROVIDER_NAMES = { chatgpt: "settings.models.provider.chatgpt", "claude-cli": "settings.models.provider.claude", gemini: "settings.models.provider.gemini", litellm: "settings.models.provider.internal" } as const;

/** Which model this chat uses, from every provider signed in (one group each), and how much it
 * thinks, in that model's provider's own words. The thinking row shows only for a model that takes it. */
export function ModelPicker({ value, onChange }: { value: ModelChoice; onChange: (choice: ModelChoice) => void }) {
  const providers = useProviders();
  const list = providers.data;
  const groups = (list?.providers ?? []).filter((row) => (row.state === "ready" || row.id === list?.default_provider) && row.models?.length);
  const models = groups.flatMap((row) => (row.models ?? []).map((model) => ({ ...model, provider: row })));
  if (!list || !models.length) return null;
  const find = (id: string | null | undefined) => models.find((model) => model.id === id);
  const current = find(value.model ?? list.default_model);
  const efforts = current?.efforts ?? [];
  const fallback = current?.provider.default_effort ?? null;
  const effort = value.effort ?? (fallback && efforts.includes(fallback) ? fallback : null);
  // A level the strings don't know yet (a new provider's) shows in its own words.
  const effortName = (level: string) => (t(`chat.effort.${level}` as StringKey) as string | undefined) ?? level;
  const defaultName = t("chat.model.default", { name: find(list.default_model)?.name ?? "" });
  // A model no longer offered still shows, so the box isn't blank.
  const model = value.model ? (find(value.model)?.name ?? value.model) : defaultName;
  const label = efforts.length && effort ? `${model} · ${effortName(effort)}` : model;
  // A level the new model doesn't take is dropped, so it never reaches a model that would refuse it.
  const pick = (id: string | null) => onChange({ model: id, effort: value.effort && (find(id ?? list.default_model)?.efforts ?? []).includes(value.effort) ? value.effort : null });
  const option = (id: string | null, name: string) => (
    <RowButton key={id ?? "default"} data-testid="model-option" aria-pressed={value.model === id} className={value.model === id ? "bg-selected" : ""} onClick={() => pick(id)}>
      <span className="min-w-0 flex-1 truncate text-md text-ink-primary">{name}</span>
      {value.model === id ? <Icon name="check" className="h-4 w-4 shrink-0 text-ink-muted" /> : null}
    </RowButton>
  );
  return (
    <div data-testid="model-picker" className="min-w-0">
      <Popover
        label={t("chat.model")}
        align="start"
        size="menu"
        trigger={
          <Pressable aria-label={t("chat.model.current", { label })} className="inline-flex max-w-full items-center gap-1 rounded-md px-2 py-1 text-sm text-ink-secondary transition-colors duration-fast hover:bg-hover hover:text-ink-primary data-[state=open]:bg-selected">
            <span className="min-w-0 truncate">{label}</span>
            <Icon name="chevronDown" className="h-3 w-3 shrink-0" />
          </Pressable>
        }
      >
        <div className="flex max-h-popover flex-col gap-1 overflow-y-auto p-1">
          {option(null, defaultName)}
          {groups.map((row) => (
            <div key={row.id} data-testid="model-group" className="flex flex-col gap-1 border-t border-line-subtle pt-1">
              <span className="px-3 pt-1 text-sm text-ink-muted">{t(PROVIDER_NAMES[row.id])}</span>
              {(row.models ?? []).map((item) => option(item.id, item.name))}
            </div>
          ))}
          {value.model && !find(value.model) ? option(value.model, value.model) : null}
          {efforts.length ? (
            <div data-testid="effort-picker" className="border-t border-line-subtle px-2 pb-1 pt-2">
              <Segmented label={t("chat.effort")} value={effort ?? undefined} options={efforts.map((level) => ({ value: level, label: effortName(level) }))} onChange={(level) => onChange({ ...value, effort: level })} />
            </div>
          ) : null}
        </div>
      </Popover>
    </div>
  );
}

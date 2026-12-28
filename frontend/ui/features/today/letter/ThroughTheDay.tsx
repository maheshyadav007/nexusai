"use client";

import { useEffect, useRef, useState } from "react";
import type { Habit, SaveHabit } from "@/ui/client/contracts.generated";
import { useTimeOnly } from "@/ui/client/format";
import { useHabits, useRemoveHabit, useSaveHabit, useStepHabit } from "@/ui/client/work";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { HABIT_ICONS, HabitGlyph, HabitMark } from "@/ui/primitives/HabitMark";
import { Input } from "@/ui/primitives/Input";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { Select } from "@/ui/primitives/Select";
import { Switch } from "@/ui/primitives/Switch";
import { TileGroup } from "@/ui/primitives/TileGroup";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";

type Draft = Required<Omit<SaveHabit, "id">>;
const NEW: Draft = { name: "", icon: "walk", every_minutes: 120, window_start: "09:00", window_end: "17:00", weekdays: true, remind: true };
const EVERY = [30, 60, 120, 180];
const WINDOWS = ["09:00-17:00", "09:00-18:00", "08:00-20:00"];

const everyWords = (minutes: number) => (minutes % 60 ? t("habits.every.minutes", { count: minutes }) : minutes === 60 ? t("habits.every.hour") : t("habits.every.hours", { count: minutes / 60 }));
/** The choices, with the one it already has when that's none of them. */
const withOwn = <T,>(choices: readonly T[], own: T) => (choices.includes(own) ? choices : [own, ...choices]);

function Choice({ label, value, options, onChange }: { label: string; value: string; options: readonly { value: string; label: string }[]; onChange: (value: string) => void }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-md text-ink-secondary">{label}</span>
      <div className="w-field shrink-0"><Select label={label} value={value} options={options} onChange={onChange} /></div>
    </div>
  );
}

function HabitForm({ habit, onDone }: { habit: Habit | null; onDone: () => void }) {
  const [draft, setDraft] = useState<Draft>(() => (habit ? { name: habit.name, icon: habit.icon, every_minutes: habit.every_minutes, window_start: habit.window_start, window_end: habit.window_end, weekdays: habit.weekdays, remind: habit.remind } : NEW));
  const save = useSaveHabit();
  const toast = useToast();
  const time = useTimeOnly();
  const name = useRef<HTMLInputElement>(null);
  const set = (change: Partial<Draft>) => setDraft((now) => ({ ...now, ...change }));
  // After the card has taken the focus itself.
  useEffect(() => { const frame = requestAnimationFrame(() => name.current?.focus()); return () => cancelAnimationFrame(frame); }, []);
  const window = `${draft.window_start}-${draft.window_end}`;
  const at = (clock: string) => time(`2000-01-01T${clock}`);
  const words = (value: string) => { const [start = "", end = ""] = value.split("-"); return t("habits.from.window", { start: at(start), end: at(end) }); };
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate({ ...draft, ...(habit ? { id: habit.id } : {}) }, { onSuccess: onDone, onError: (error) => toast({ title: error.message, tone: "danger" }) });
      }}
    >
      <Input ref={name} aria-label={t("habits.name")} placeholder={t("habits.name")} maxLength={40} autoComplete="off" value={draft.name} onChange={(event) => set({ name: event.target.value })} />
      <TileGroup shape="icon" label={t("habits.icon")} value={draft.icon} tiles={HABIT_ICONS.map((icon) => ({ value: icon, label: t(`habits.icon.${icon}`), preview: <HabitGlyph icon={icon} /> }))} onChange={(icon) => set({ icon })} />
      <Choice label={t("habits.every")} value={String(draft.every_minutes)} options={withOwn(EVERY, draft.every_minutes).map((minutes) => ({ value: String(minutes), label: everyWords(minutes) }))} onChange={(value) => set({ every_minutes: Number(value) })} />
      <Choice label={t("habits.from")} value={window} options={withOwn(WINDOWS, window).map((value) => ({ value, label: words(value) }))} onChange={(value) => { const [window_start = "", window_end = ""] = value.split("-"); set({ window_start, window_end }); }} />
      <Choice label={t("habits.on")} value={draft.weekdays ? "weekdays" : "all"} options={[{ value: "weekdays", label: t("habits.on.weekdays") }, { value: "all", label: t("habits.on.all") }]} onChange={(value) => set({ weekdays: value === "weekdays" })} />
      <Switch label={t("habits.remind")} checked={draft.remind} onChange={(remind) => set({ remind })} />
      <div className="flex justify-end pt-1"><Button type="submit" variant="primary" loading={save.isPending} disabled={!draft.name.trim()}>{t(habit ? "habits.save" : "habits.saveNew")}</Button></div>
    </form>
  );
}

/** Small things that repeat within the day, one round mark each: a click fills a step. A time that
 *  passed is never late, the mark only stays lower. */
export function ThroughTheDay({ today }: { today: string }) {
  const habits = useHabits(today);
  const step = useStepHabit();
  const remove = useRemoveHabit();
  const toast = useToast();
  // The card's habit; null for a new one.
  const [card, setCard] = useState<{ open: boolean; habit: Habit | null }>({ open: false, habit: null });
  const failed = { onError: (error: Error) => toast({ title: error.message, tone: "danger" as const }) };
  if (!habits.data) return null;
  const items = (habit: Habit): MenuItem[] => [
    { id: "once", label: t("habits.once"), disabled: habit.done >= habit.of, onSelect: () => step.mutate({ id: habit.id }, failed) },
    ...(habit.done ? [{ id: "back", label: t("habits.back"), onSelect: () => step.mutate({ id: habit.id, by: -1 }, failed) }] : []),
    // Once the menu has gone and given the focus back, or that would close the card.
    { id: "edit", label: t("habits.edit"), onSelect: () => void setTimeout(() => setCard({ open: true, habit }), 0) },
    { id: "remove", label: t("habits.remove"), danger: true, divider: true, onSelect: () => remove.mutate({ id: habit.id }, { ...failed, onSuccess: () => toast({ title: t("habits.removed", { name: habit.name }), action: { label: t("habits.undo"), run: () => remove.mutate({ id: habit.id, removed: false }, failed) } }) }) },
  ];
  return (
    <section aria-label={t("habits.title")} data-testid="through-the-day" className="flex flex-col gap-2">
      <h2 className="text-lg font-medium text-ink-primary">{t("habits.title")}</h2>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
        {habits.data.habits.filter((habit) => habit.today).map((habit) => (
          <ContextMenu key={habit.id} items={items(habit)}>
            <Pressable data-testid="habit" onClick={() => { if (habit.done < habit.of) step.mutate({ id: habit.id }, failed); }} className="-mx-2 flex min-h-header select-none items-center gap-3 rounded-md px-2 text-md text-ink-primary transition-colors duration-fast hover:bg-hover data-[state=open]:bg-hover">
              <HabitMark icon={habit.icon} done={habit.done} of={habit.of} />
              {habit.name}
              <span className="text-sm tabular-nums text-ink-muted">{t("habits.count", { done: habit.done, of: habit.of })}</span>
            </Pressable>
          </ContextMenu>
        ))}
        <Popover
          align="start" label={t(card.habit ? "habits.edit" : "habits.add")} open={card.open} onOpenChange={(open) => setCard({ open, habit: null })}
          trigger={<Pressable aria-label={t("habits.add")} title={t("habits.add")} className="flex h-6 w-6 items-center justify-center rounded-full border border-dashed border-line-strong text-ink-muted transition-colors duration-fast hover:border-solid hover:text-ink-primary data-[state=open]:border-solid data-[state=open]:text-ink-primary"><Icon name="add" className="h-3 w-3" /></Pressable>}
        >
          <HabitForm key={card.habit?.id ?? "new"} habit={card.habit} onDone={() => setCard({ open: false, habit: null })} />
        </Popover>
      </div>
    </section>
  );
}

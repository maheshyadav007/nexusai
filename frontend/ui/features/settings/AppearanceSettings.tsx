"use client";

import { useSettings, useUpdateSettings } from "@/ui/client/settings";
import { Card } from "@/ui/primitives/Card";
import { Segmented } from "@/ui/primitives/Segmented";
import { Select } from "@/ui/primitives/Select";
import { Field } from "@/ui/primitives/Field";
import { useLeadName } from "@/ui/client/home";
import { SettingRow } from "@/ui/primitives/SettingRow";
import { Switch } from "@/ui/primitives/Switch";
import { TileGroup } from "@/ui/primitives/TileGroup";
import { t } from "@/ui/strings";
import { FONT_PAIRS, LETTER_FONTS, type FontPair, type LetterFont } from "@/ui/theme/font-catalog";
import { ACCENTS as THEME_ACCENTS, THEMES } from "@/ui/theme/generated/theme-list";

// The colours come from the theme files, so adding one there is all it takes to offer it here.
const ACCENTS = THEME_ACCENTS.map((accent) => ({ value: accent.id as string, label: accent.name as string }));

// Each option shows itself: lines drawn tight to loose, and the letters at each size.
const DENSITY_GAP = { compact: "gap-px", comfortable: "gap-1", spacious: "gap-2" } as const;
const SIZE_SAMPLE = { small: "text-sm", medium: "text-md", large: "text-xl" } as const;

const DENSITIES = (["compact", "comfortable", "spacious"] as const).map((value) => ({
  value,
  label: t(`settings.density.${value}`),
  preview: <span className={`flex w-5 flex-col ${DENSITY_GAP[value]}`}>{[0, 1, 2].map((line) => <span key={line} className="h-px w-full bg-current" />)}</span>,
}));

const TEXT_SIZES = (["small", "medium", "large"] as const).map((value) => ({
  value,
  label: t(`settings.textSize.${value}`),
  preview: <span className={`leading-none ${SIZE_SAMPLE[value]}`}>{t("settings.textSize.sample")}</span>,
}));

function FontPreview({ pair }: { pair: FontPair }) {
  // The tile carries the pair's own fonts, whatever pair is on now.
  return (
    <span data-font-preview={pair} className="flex w-thumb-wide flex-col gap-1 rounded-md bg-surface-page p-4 text-left shadow-raised">
      <span className="ink-tone font-serif text-xl">{t("settings.font.sample.title")}</span>
      <span className="font-sans text-sm text-ink-secondary">{t("settings.font.sample.body")}</span>
    </span>
  );
}

function ThemePreview({ theme, accent }: { theme: string; accent: string }) {
  // Scoped to its own theme, so it shows that theme's real colors in the chosen accent.
  return (
    <span data-theme={theme} data-accent={accent} className="flex h-7 w-rail flex-col justify-end gap-1 overflow-hidden rounded-sm border border-line-subtle bg-surface-page p-1">
      <span className="h-1 w-3/4 rounded-full bg-ink-primary" />
      <span className="h-1 w-1/2 rounded-full bg-ink-muted" />
      <span className="h-1 w-1/4 rounded-full bg-accent-fill" />
    </span>
  );
}

function SystemPreview({ accent }: { accent: string }) {
  return (
    <span className="flex h-7 w-rail overflow-hidden rounded-sm border border-line-subtle">
      {THEMES.slice(0, 2).map((theme) => (
        <span key={theme.id} data-theme={theme.id} data-accent={accent} className="flex flex-1 flex-col justify-end gap-1 bg-surface-page p-1">
          <span className="h-1 w-full rounded-full bg-ink-primary" />
          <span className="h-1 w-1/2 rounded-full bg-accent-fill" />
        </span>
      ))}
    </span>
  );
}

function AccentPreview({ accent, theme }: { accent: string; theme: string }) {
  return <span data-theme={theme} data-accent={accent} className="block h-5 w-5 rounded-full bg-accent-fill" />;
}

const PAIRS = Object.keys(FONT_PAIRS) as FontPair[];
// Each brief font is listed in itself (2026-12-05).
const LETTERS = (Object.keys(LETTER_FONTS) as LetterFont[]).map((value) => ({ value, label: t(`settings.letterFont.${value}`), letterFont: value }));

export function AppearanceSettings({ brief = false }: { brief?: boolean }) {
  const settings = useSettings();
  const update = useUpdateSettings();
  const lead = useLeadName();
  // A colour no longer offered shows as the default, which is what the page draws with.
  const saved = settings.data?.accent;
  const accent = (saved && ACCENTS.some((option) => option.value === saved) ? saved : ACCENTS[0]?.value) ?? "";
  const current = settings.data?.theme && settings.data.theme !== "system" ? settings.data.theme : THEMES[0]?.id ?? "";
  if (brief) return <div className="grid gap-3 border-y border-line-subtle py-3 md:grid-cols-2" aria-busy={settings.isPending}>
    <Field label={t("settings.theme")}>{({ id }) => <Select id={id} value={settings.data?.theme ?? "system"} options={[...THEMES.map(theme => ({ value: theme.id as string, label: theme.name })), { value: "system", label: t("settings.theme.system") }]} onChange={theme => update.mutate({ theme })} />}</Field>
    <Field label={t("settings.accent")}>{({ id }) => <Select id={id} value={accent} options={ACCENTS} onChange={accent => update.mutate({ accent })} />}</Field>
    {update.isError || settings.isError ? <p role="alert" className="text-sm text-status-danger">{t("settings.error")}</p> : null}
  </div>;
  return (
    <div className="flex flex-col gap-5" aria-busy={settings.isPending}>
      <Card title={t("settings.appearance.look")} description={t("settings.appearance.description")}>
        <SettingRow label={t("settings.theme")} wide>
          <TileGroup
            label={t("settings.theme")}
            value={settings.data?.theme}
            onChange={(theme) => update.mutate({ theme })}
            tiles={[
              ...THEMES.map((theme) => ({ value: theme.id as string, label: theme.name, preview: <ThemePreview theme={theme.id} accent={accent} /> })),
              { value: "system", label: t("settings.theme.system"), preview: <SystemPreview accent={accent} /> },
            ]}
          />
        </SettingRow>
        <SettingRow label={t("settings.accent")} wide>
          <TileGroup shape="swatch" label={t("settings.accent")} value={settings.data?.accent} onChange={(accent) => update.mutate({ accent })} tiles={ACCENTS.map((accent) => ({ value: accent.value, label: accent.label, preview: <AccentPreview accent={accent.value} theme={current} /> }))} />
        </SettingRow>
        <SettingRow label={t("appearance.islandWords", { agent: lead })} description={t("appearance.islandWords.note", { agent: lead })}>
          <div className="flex justify-end">
            <Switch label={t("appearance.islandWords", { agent: lead })} hideLabel checked={settings.data?.island_words ?? true} onChange={(island_words) => update.mutate({ island_words })} />
          </div>
        </SettingRow>
      </Card>
      <Card title={t("settings.font")} description={t("settings.font.description")}>
        <TileGroup label={t("settings.font")} value={settings.data?.font} onChange={(font) => update.mutate({ font })} tiles={PAIRS.map((pair) => ({ value: pair, label: t(`settings.font.${pair}`), detail: t(`settings.font.${pair}.detail`), preview: <FontPreview pair={pair} /> }))} />
        <SettingRow label={t("settings.letterFont")} description={t("settings.letterFont.description")}>
          <Select label={t("settings.letterFont")} value={settings.data?.letter_font} options={LETTERS} onChange={(letter) => update.mutate({ letter_font: letter as LetterFont })} />
        </SettingRow>
      </Card>
      <Card title={t("settings.appearance.layout")}>
        <SettingRow label={t("settings.density")} wide>
          <Segmented hideLabel label={t("settings.density")} value={settings.data?.density} options={DENSITIES} onChange={(density) => update.mutate({ density })} />
        </SettingRow>
        <SettingRow label={t("settings.textSize")} wide>
          <Segmented hideLabel label={t("settings.textSize")} value={settings.data?.text_size} options={TEXT_SIZES} onChange={(text_size) => update.mutate({ text_size })} />
        </SettingRow>
      </Card>
      {update.isError || settings.isError ? (
        <p role="alert" className="text-sm text-status-danger">
          {t("settings.error")}
        </p>
      ) : null}
    </div>
  );
}

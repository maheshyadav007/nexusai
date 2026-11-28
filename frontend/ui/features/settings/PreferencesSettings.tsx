"use client";

import { useSettings, useUpdateSettings } from "@/ui/client/settings";
import { Button } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { Kbd } from "@/ui/primitives/Kbd";
import { Select } from "@/ui/primitives/Select";
import { SettingRow } from "@/ui/primitives/SettingRow";
import { t } from "@/ui/strings";

const SCREENS = [
  { value: "today", label: t("nav.today") },
  { value: "inbox", label: t("nav.priority") },
] as const;
const DATES = [
  { value: "system", label: t("preferences.system") },
  { value: "day-month", label: t("preferences.date.dayMonth") },
  { value: "month-day", label: t("preferences.date.monthDay") },
  { value: "iso", label: t("preferences.date.iso") },
] as const;
const TIMES = [
  { value: "system", label: t("preferences.system") },
  { value: "12", label: t("preferences.time.12") },
  { value: "24", label: t("preferences.time.24") },
] as const;

const IMAGES = [
  { value: "load", label: t("preferences.images.load") },
  { value: "block", label: t("preferences.images.block") },
] as const;

export function PreferencesSettings() {
  const settings = useSettings();
  const update = useUpdateSettings();
  return (
    <Card title={t("settings.section.preferences")}>
      <SettingRow label={t("preferences.screen")}>
        <Select compact label={t("preferences.screen")} {...(settings.data?.default_screen ? { value: settings.data.default_screen } : {})} options={SCREENS} onChange={(default_screen) => update.mutate({ default_screen: default_screen as "today" | "inbox" })} />
      </SettingRow>
      <SettingRow label={t("preferences.date")}>
        <Select compact label={t("preferences.date")} {...(settings.data?.date_format ? { value: settings.data.date_format } : {})} options={DATES} onChange={(date_format) => update.mutate({ date_format: date_format as (typeof DATES)[number]["value"] })} />
      </SettingRow>
      <SettingRow label={t("preferences.images")} description={t("preferences.images.hint")}>
        <Select compact label={t("preferences.images")} {...(settings.data?.remote_images ? { value: settings.data.remote_images } : {})} options={IMAGES} onChange={(remote_images) => update.mutate({ remote_images: remote_images as "load" | "block" })} />
      </SettingRow>
      <SettingRow label={t("preferences.time")}>
        <Select compact label={t("preferences.time")} {...(settings.data?.time_format ? { value: settings.data.time_format } : {})} options={TIMES} onChange={(time_format) => update.mutate({ time_format: time_format as (typeof TIMES)[number]["value"] })} />
      </SettingRow>
    </Card>
  );
}

/** What the keyboard does in the app; the button opens the same sheet as ? (TODO 4c). */
export function KeyboardSettings() {
  return (
    <Card title={t("keyboard.title")}>
      <SettingRow label={t("shortcuts.show")} description={t("shortcuts.show.hint")}>
        <Button variant="quiet" onClick={() => window.dispatchEvent(new KeyboardEvent("keydown", { key: "?" }))}>
          {t("shortcuts.show")} <Kbd>?</Kbd>
        </Button>
      </SettingRow>
    </Card>
  );
}

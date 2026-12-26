import type { NightRun, Pipeline, RoutineRunRow } from "@/ui/client/contracts.generated";
import { useTimeOnly } from "@/ui/client/format";
import { usePausePipeline, usePipelines, useSchedules, useSetBuiltIn, useSetDefaults } from "@/ui/client/work";
import { t } from "@/ui/strings";
import { nightGap } from "./nightGap";

export const NIGHT = "night-shift";
export const TIME_CHECK = "time-check";
// The trigger behind the built-in that reads new mail.
export const NEW_MAIL = "mail-received";

/** One that comes with the app, whatever runs it: a schedule, new mail, a timer with no agent or
 *  the check of times. They're told apart here once, so a list, a menu and a page needn't. */
export interface BuiltIn {
  /** Its page's address, after /agent/schedules/built-in/. */
  key: string;
  testid: string;
  name: string;
  about: string;
  enabled: boolean;
  /** False while it can't be turned on or off, such as mail with no account. */
  available: boolean;
  /** When it runs, in full. */
  starts: string;
  /** Its time of day (HH:MM), for one that has one. */
  time: string | null;
  next: string | null;
  /** The row that runs it, for its runs and Run now. */
  schedule: number | null;
  trigger: string | null;
  pipeline: Pipeline | null;
  /** The night shift's runs, which tell more than a chat. */
  nights: readonly NightRun[] | null;
  waiting: boolean;
  last: RoutineRunRow | null;
  editable: boolean;
}

export function useBuiltIns(): { rows: BuiltIn[]; pending: boolean } {
  const schedules = useSchedules();
  const pipelines = usePipelines();
  const clock = useTimeOnly();
  const list = schedules.data;
  if (!list) return { rows: [], pending: schedules.isPending };
  const at = (time: string) => clock(`2000-01-01T${time}`);
  const plain = { available: true, time: null, next: null, schedule: null, trigger: null, pipeline: null, nights: null, waiting: false, last: null, editable: false };
  const every = list.night_shift_every ?? 1;
  const rows: BuiltIn[] = [
    ...(list.night_shift_time ? [{
      ...plain, key: NIGHT, testid: NIGHT, name: list.night_shift_name ?? "", about: t("routines.night.about"), enabled: list.night_shift_enabled ?? false,
      starts: every > 1 ? t("routines.night.at", { gap: nightGap(every), time: at(list.night_shift_time) }) : t("schedules.cadence.day", { time: at(list.night_shift_time) }),
      time: list.night_shift_time, next: list.night_shift_next ?? null, schedule: list.night_shift_id ?? null, nights: list.nights ?? [], waiting: list.night_shift_waiting ?? false, editable: true,
    }] : []),
    ...(list.built_in ?? []).map((routine): BuiltIn => ({
      ...plain, key: routine.name, testid: "built-in-routine", name: routine.title, about: routine.description, enabled: routine.enabled,
      starts: routine.time ? t("schedules.cadence.day", { time: at(routine.time) }) : t("routines.wait.mail"),
      time: routine.time ?? null, next: routine.next_run ?? null, schedule: routine.routine ?? null, trigger: routine.time ? null : NEW_MAIL, last: routine.last_run ?? null, editable: true,
    })),
    ...(pipelines.data?.pipelines ?? []).map((row): BuiltIn => ({
      ...plain, key: row.id, testid: "pipeline", name: row.title, about: t("routines.sync.about"), enabled: row.state !== "stopped", available: row.available ?? true, starts: row.cadence, next: row.next_run ?? null, pipeline: row,
    })),
    { ...plain, key: TIME_CHECK, testid: TIME_CHECK, name: t("schedules.timeCheck"), about: t("routines.timeCheck.about"), enabled: list.time_check_enabled, starts: t("routines.always") },
  ];
  return { rows, pending: pipelines.isPending };
}

/** Turns one on or off, through whichever switch is its own. */
export function useBuiltInSwitch() {
  const builtIn = useSetBuiltIn();
  const defaults = useSetDefaults();
  const pause = usePausePipeline();
  return (row: BuiltIn, enabled: boolean, told: { onSuccess?: () => void; onError?: (error: Error) => void } = {}) => {
    if (row.key === NIGHT) defaults.mutate({ night_shift_enabled: enabled }, told);
    else if (row.key === TIME_CHECK) defaults.mutate({ time_check_enabled: enabled }, told);
    else if (row.pipeline) pause.mutate({ id: row.key, paused: !enabled }, told);
    else builtIn.mutate({ name: row.key, enabled }, told);
  };
}

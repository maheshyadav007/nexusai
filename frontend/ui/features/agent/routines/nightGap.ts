import { t } from "@/ui/strings";

/** How far apart the Night shift's runs are: "Daily", "Every 3 days". */
export const nightGap = (days: number) => (days === 1 ? t("routines.night.daily") : t("routines.night.days", { count: days }));

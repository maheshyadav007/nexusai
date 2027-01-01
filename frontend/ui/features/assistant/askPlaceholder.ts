import { t } from "@/ui/strings";

/** The box's invitation. The agent's name arrives after the box does, so it can do without. */
export const askPlaceholder = (agent: string) =>
  agent ? t("sessions.prompt.placeholder", { agent }) : t("sessions.prompt.placeholder.unnamed");

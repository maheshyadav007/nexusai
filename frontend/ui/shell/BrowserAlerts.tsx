"use client";

import { useEffect, useRef } from "react";
import { useEvents } from "@/ui/client/events";
import { useSettings } from "@/ui/client/settings";
import { appInFront, desktopApi } from "@/ui/client/desktop";
import { alertFor, isQuiet } from "@/ui/client/alerts";
import { playChime } from "@/ui/client/sound";
import { useQuietHours } from "@/ui/client/work";
import { t } from "@/ui/strings";

/** Sounds here, and pop-ups (desktop or another tab) for what needs the person; see alertFor. */
export function BrowserAlerts() {
  const { subscribe } = useEvents();
  const settings = useSettings();
  const quiet = useQuietHours();
  const latest = useRef({ muted: false, off: [] as readonly string[], quiet: quiet.data });
  latest.current = { muted: settings.data?.sound_muted ?? false, off: settings.data?.sound_off ?? [], quiet: quiet.data };
  useEffect(
    () =>
      subscribe((event) => {
        const now = latest.current;
        const hushed = Boolean(now.quiet?.enabled && isQuiet(now.quiet.start ?? "", now.quiet.end ?? "", new Date()));
        const alert = alertFor(event, { muted: now.muted, off: now.off, hushed, inFront: appInFront(), finished: t("sound.kind.finished") });
        if (!alert) return;
        const { pop, sound } = alert;
        const desktop = desktopApi();
        if (pop && desktop) {
          void desktop.notify({ title: pop.title || t("app.name"), body: pop.body, link: pop.link, silent: !sound }).catch(() => { if (sound) playChime(); });
          return;
        }
        if (sound) playChime();
        if (!pop || typeof Notification === "undefined" || Notification.permission !== "granted") return;
        const shown = new Notification(pop.title || t("app.name"), { body: pop.body });
        shown.onclick = () => {
          window.focus();
          window.location.assign(pop.link);
        };
      }),
    [subscribe],
  );
  return null;
}

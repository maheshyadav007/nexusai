"use client";

export interface DesktopStatus {
  state: "idle" | "checking" | "available" | "downloading" | "installing" | "ready" | "current" | "error";
  version: string;
  availableVersion: string | null;
  percent: number;
  error: string | null;
  configured: boolean;
}
/** The quick-ask box: its shortcut, and whether it can read what's selected in other apps. */
export interface QuickAskStatus {
  shortcut: string;
  enabled: boolean;
  selection: boolean;
  /** Open by tapping Ctrl twice (Option on a Mac); older desktop builds don't send it. */
  doubleTap?: boolean;
  /** Whether the double tap is being heard: on a Mac it needs Accessibility. */
  doubleTapActive?: boolean;
  /** Whether the shortcut is held right now; another app may have it. */
  registered: boolean;
  /** On a Mac, reading the selection needs Accessibility. */
  selectionAllowed: boolean;
  platform: string;
  /** Whether the box is on screen. */
  visible: boolean;
  error?: "taken" | "invalid";
}
export interface QuickAskChange { shortcut?: string; enabled?: boolean; selection?: boolean; doubleTap?: boolean }
/** Opening NexusAI when the computer starts. Only an installed app can; a development run says it isn't supported. */
export interface StartupStatus { supported: boolean; enabled: boolean }
export interface StartupApi {
  (action: "status"): Promise<StartupStatus>;
  (action: "set", value: boolean): Promise<StartupStatus>;
}
export interface QuickAskApi {
  (action: "status" | "allow-selection" | "open"): Promise<QuickAskStatus>;
  (action: "update", value: QuickAskChange): Promise<QuickAskStatus>;
  (action: "resize", value: number): Promise<null>;
  /** The box a press asked for is drawn, this tall; the window shows only then. */
  (action: "ready", value: number): Promise<null>;
  (action: "hide"): Promise<null>;
  /** The shortcut's last press, if the page hasn't had it yet. */
  (action: "take"): Promise<{ selection: string; shortcut: string } | null>;
  (action: "open-in-app", value: string): Promise<null>;
}
export interface DesktopApi {
  platform: string;
  caption: (colors: { color: string; symbolColor: string }) => Promise<void>;
  status: () => Promise<DesktopStatus>;
  action: (action: "check" | "download" | "install" | "restart" | "quit" | "logs" | "retry-shutdown") => Promise<DesktopStatus>;
  notify: (notice: { title: string; body?: string; link?: string; silent?: boolean }) => Promise<boolean>;
  quick?: QuickAskApi;
  startup?: StartupApi;
  /** The system's folder dialog; null when cancelled. Older desktop builds don't have it. */
  pickFolder?: () => Promise<string | null>;
  onQuickOpen?: (listener: (detail: { selection: string; shortcut: string }) => void) => () => void;
  /** Double-tapping the key while NexusAI is in front: open its chat. Older desktop builds lack it. */
  onOpenChat?: (listener: () => void) => () => void;
}
declare global { interface Window { nexusDesktop?: DesktopApi } }
export const desktopApi = () => typeof window === "undefined" ? undefined : window.nexusDesktop;

/** Whether the person is looking at the app now. A notice shows inside the app when they are and
 * from the system when they aren't, never both. */
export const appInFront = (): boolean => typeof document !== "undefined" && document.visibilityState === "visible" && document.hasFocus();

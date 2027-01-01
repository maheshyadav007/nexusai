"use client";

import type { RewriteText, ListRoutineRuns, ListMemory, QueueAction, ResolveMemory, RestoreMemory, SaveCheck, SaveRoutine, SetDefaults, FeedbackRow, EditAgentPart, RestoreAgentPart } from "./contracts.generated";

import { useCallback } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { command, query } from "./api";
import type { RenameAgent, SetMascot, BudgetSettings, ContextSettings, SaveTrigger, GetCockpitEvents, MailAgentSettings, QuietHours, Schedule, SaveMemory, SaveReminder, SaveTask, SaveTodo, FinishTodo, HabitList, RemoveHabit, SaveHabit, StepHabit, PinTodos, SendCheckSettings, SetSessionContext, GuardRules, SaveModelProvider, ListProviderModels } from "./contracts.generated";
import { useHomeReady } from "./home";
import { useGenerationCommand } from "./generation";
import { askAboutRest } from "./rest";
import { localNow, todosOf, todoView } from "./todos";
import { useCategories } from "./mail";
import { useApprovals } from "./sessions";

export function useReady<T>(key: readonly unknown[], fn: () => Promise<T>) {
  const ready = useHomeReady();
  return useQuery({ queryKey: key, queryFn: fn, enabled: ready });
}

export function useCommand<I, R>(keys: readonly string[], run: (input: I) => Promise<R>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => {
      for (const key of keys) void client.invalidateQueries({ queryKey: [key] });
    },
  });
}

export const useToday = () => useReady(["today"], () => query("today.view", {}));
// Matters: one record for each real thing going on. Every change to its work changes these too.
const MATTER_KEYS = ["matters", "tasks", "reminders", "today", "threads", "thread"];
export const useMattersBrief = () => useReady(["matters", "brief"], () => query("matters.brief", {}));
/** The matters from a day for so many days. While more days load, the ones shown stay. */
export function useMattersWeek(start: string, days: number) {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["matters", "week", start, days], queryFn: () => query("matters.week", { start, days }), enabled: ready, placeholderData: keepPreviousData });
}
export const useMatterList = (includeDone: boolean) => useReady(["matters", "list", includeDone], () => query("matters.list", { include_done: includeDone }));
export function useMatter(id: number | null) {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["matters", "one", id], queryFn: () => query("matters.get", { id: id as number }), enabled: ready && id !== null });
}
/** Loads a matter ahead, so moving to it shows it at once. */
export function usePrefetchMatter(): (id: number) => void {
  const client = useQueryClient();
  return useCallback((id: number) => void client.prefetchQuery({ queryKey: ["matters", "one", id], queryFn: () => query("matters.get", { id }), staleTime: 30_000 }), [client]);
}
export const useMatterDone = () => useCommand(MATTER_KEYS, (id: number) => command("matters.done", { id }));
export const useMatterReopen = () => useCommand(MATTER_KEYS, (id: number) => command("matters.reopen", { id }));
export const useMatterDismiss = () => useCommand(MATTER_KEYS, (id: number) => command("matters.dismiss", { id }));
export const useMatterUndismiss = () => useCommand(MATTER_KEYS, (id: number) => command("matters.undismiss", { id }));
export const useUnlinkThread = () => useCommand(MATTER_KEYS, (thread: number) => command("matters.unlink", { thread }));
export const useMatterRelated = (ref: string | null) => {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["matters", "related", ref], queryFn: () => query("matters.related", { ref: ref as string }), enabled: ready && Boolean(ref), staleTime: 0 });
};
export const useCloseMatterItems = () => useCommand(MATTER_KEYS, (input: { trigger: string; close: string[]; keep: string[] }) => command("matters.closeItems", input));
export const useReopenMatterItems = () => useCommand(MATTER_KEYS, (refs: string[]) => command("matters.reopenItems", { refs }));
export const useMergeMatter = () => useCommand(MATTER_KEYS, (input: { id: number; into: number }) => command("matters.merge", input));
export const useUnmergeMatter = () => useCommand(MATTER_KEYS, (id: number) => command("matters.unmerge", { id }));
export const useChannel = () => useReady(["channel"], () => query("channel.list", {}));
export const useRespondChannel = () => useCommand(["channel"], (input: { id: number; answer: string }) => command("channel.respond", input));
export const useDismissChannel = () => useCommand(["channel"], (id: number) => command("channel.dismiss", { id }));

export const useTasks = (includeDone: boolean) => useReady(["tasks", includeDone], () => query("tasks.list", { include_done: includeDone }));
export function useSaveTask() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: SaveTask) => command("tasks.save", input),
    onMutate: async (input) => {
      await client.cancelQueries({ queryKey: ["tasks"] });
      const previous = client.getQueriesData<{ tasks: import("./contracts.generated").Task[] }>({ queryKey: ["tasks"] });
      if (input.id) client.setQueriesData<{ tasks: import("./contracts.generated").Task[] }>({ queryKey: ["tasks"] }, (data) => data ? { ...data, tasks: data.tasks.map((task) => task.id === input.id ? { ...task, ...input, id: task.id } : task) } : data);
      return { previous };
    },
    onError: (_error, input, saved) => saved?.previous.forEach(([key, value]) => {
      const before = value?.tasks.find((task) => task.id === input.id);
      if (before) client.setQueryData<typeof value>(key, (data) => data ? { ...data, tasks: data.tasks.map((task) => task.id === input.id ? before : task) } : data);
    }),
    // Finishing a task asks about the rest of its matter, wherever it was ticked.
    onSuccess: (_done, input) => {
      if (input.id && input.status === "done") askAboutRest(`task:${input.id}`);
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: ["tasks"] });
      void client.invalidateQueries({ queryKey: ["today"] });
      void client.invalidateQueries({ queryKey: ["matters"] });
    },
  });
}
export const useRemoveTask = () => useCommand(["tasks"], (id: number) => command("tasks.remove", { id }));
/** Messages waiting for a Send: every one, or all those a chat wrote outside a task. */
export const usePrepared = (session?: string) => useReady(["prepared", session ?? null], () => query("tasks.prepared", { session: session ?? null }));
export const useReminders = (includeDone = false) => useReady(["reminders", includeDone], () => query("reminders.list", { include_done: includeDone }));
export const useSaveReminder = () => useCommand(["reminders"], (input: SaveReminder) => command("reminders.save", input));
export const useSnooze = () => useCommand(["reminders"], (input: { id: number; minutes: number }) => command("reminders.snooze", input));
export const useRemoveReminder = () => useCommand(["reminders"], (id: number) => command("reminders.remove", { id }));

export const TODO_KEYS = ["tasks", "reminders", "today", "matters"];
export const useSaveTodo = () => useCommand(TODO_KEYS, (input: SaveTodo) => command("todos.save", input));
export function useFinishTodo() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: FinishTodo) => command("todos.done", input),
    onSuccess: (_done, input) => {
      for (const key of TODO_KEYS) void client.invalidateQueries({ queryKey: [key] });
      // Finishing one asks about the rest of its matter, wherever it was ticked.
      if (input.done !== false && input.kind === "task") askAboutRest(`task:${input.id}`);
    },
  });
}
export const useTodoPins = () => useReady(["todo-pins"], () => query("todos.pins", {}));
export const usePinTodos = () => useCommand(["todo-pins"], (input: PinTodos) => command("todos.pin", input));

/** Small things that repeat within the day. The date is part of the key, so midnight starts the counts again. */
export const useHabits = (day: string) => useReady(["habits", day], () => query("habits.list", {}));
export const useSaveHabit = () => useCommand(["habits"], (input: SaveHabit) => command("habits.save", input));
export const useRemoveHabit = () => useCommand(["habits"], (input: RemoveHabit) => command("habits.remove", input));
export function useStepHabit() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: StepHabit) => command("habits.step", input),
    // The level rises under the finger; the answer only confirms it.
    onMutate: async ({ id, by = 1 }) => {
      await client.cancelQueries({ queryKey: ["habits"] });
      client.setQueriesData<HabitList>({ queryKey: ["habits"] }, (data) => data && { habits: data.habits.map((habit) => (habit.id === id ? { ...habit, done: Math.max(0, Math.min(habit.done + by, habit.of)) } : habit)) });
    },
    onSettled: () => void client.invalidateQueries({ queryKey: ["habits"] }),
  });
}

export const useSchedules = () => useReady(["schedules"], () => query("schedules.list", {}));
export const useSaveSchedule = () => useCommand(["schedules"], (input: Schedule) => command("schedules.save", input));
export const useRemoveSchedule = () => useCommand(["schedules"], (id: number) => command("schedules.remove", { id }));
export const useRunSchedule = () => useCommand(["schedules"], (id: number) => command("schedules.runNow", { id }));
export const useRoutineRuns = (input: ListRoutineRuns) => useReady(["routine-runs", input], () => query("routines.runs", input));
export const useRunAgain = () => useCommand(["routine-runs", "schedules", "triggers"], (run: number) => command("routines.runAgain", { run }));
export const useRoutines = () => useReady(["routines"], () => query("routines.list", {}));
export const useRoutineProposals = (session: string) => useReady(["routines", "proposed", session], () => query("routines.list", { proposed_in: session }));
export const useRoutine = (id: number) => useReady(["routine", id], () => query("routines.get", { id }));
export const useKeepRoutine = () => useCommand(["routines", "schedules", "triggers", "checks"], (id: number) => command("routines.keep", { id }));
export const useRemoveRoutine = () => useCommand(["routines", "schedules", "triggers", "checks"], (id: number) => command("routines.remove", { id }));
export const useSetRoutineEnabled = () => useCommand(["routines", "routine", "schedules", "triggers", "checks"], (input: { id: number; enabled: boolean }) => command("routines.setEnabled", input));
export const useSetRoutineInputs = () => useCommand(["routine", "routines"], (input: { id: number; arguments: Record<string, string> }) => command("routines.setInputs", input));
export const useRestoreRoutine = () => useCommand(["routine", "routines", "schedules"], (input: { id: number; version: number }) => command("routines.restore", input));
export const useRoutineSeen = () => useCommand(["routine", "routines"], (id: number) => command("routines.seen", { id }));
/** Today on the ruler. The date is part of the key, so midnight brings a new day. */
export const useRoutineDay = (date: string) => useReady(["routine-day", date], () => query("routines.day", {}));
export const useSaveRoutine = () => useCommand(["routine", "routines", "schedules", "triggers", "checks", "routine-day"], (input: SaveRoutine) => command("routines.save", input));
export const useSkipRoutine = () => useCommand(["routine", "routines", "schedules", "routine-day"], (input: { id: number; skip: boolean }) => command("routines.skipNext", input));
export const useRunRoutine = () => useCommand(["routine", "routines"], (id: number) => command("routines.runNow", { id }));
export const useChecks = () => useReady(["checks"], () => query("checks.list", {}));
export const useSaveCheck = () => useCommand(["checks"], (input: SaveCheck) => command("checks.save", input));
export const useRemoveCheck = () => useCommand(["checks"], (id: number) => command("checks.remove", { id }));
export const useRunCheck = () => useCommand(["checks"], (id: number) => command("checks.run", { id }));
export const useSetBuiltIn = () => useCommand(["schedules"], (input: { name: string; enabled: boolean }) => command("schedules.setBuiltIn", input));
export const useSetDefaults = () => useCommand(["schedules"], (input: SetDefaults) => command("schedules.setDefaults", input));

export const useMailAgent = () => useReady(["mail-agent"], () => query("mailAgent.get", {}));
export const useSaveMailAgent = () => useCommand(["mail-agent"], (input: MailAgentSettings) => command("mailAgent.save", input));
export const useKnowledge = () => useReady(["knowledge"], () => query("mailAgent.knowledge", {}));
export const useReadMore = () => useCommand(["knowledge", "mail-agent", "cockpit"], (count: number) => command("mailAgent.readMore", { count }));
export const useReactToBrief = () => useCommand(["today", "knowledge", "memory"], (input: { session: string; artifact?: number; comment: string }) => command("brief.react", input));
export const useTickBriefLine = () => useCommand(["today"], (input: { artifact: number; text: string; done: boolean }) => command("brief.tick", input));
export const useAgents = () => useReady(["agents"], () => query("agents.registry", {}));

// Agent cards: who each agent is. Names come only from here, never from the code.
export const useAgentCards = () => useReady(["agent-cards"], () => query("agents.cards", {}));
export const useRenameAgent = () => useCommand(["agent-cards", "sessions", "agents"], (input: RenameAgent) => command("agent.rename", input));
export const useResetAgentName = () => useCommand(["agent-cards", "sessions", "agents"], (input: { id: string }) => command("agent.resetName", input));
export const useSetMascot = () => useCommand(["agent-cards"], (input: SetMascot) => command("agent.setMascot", input));
export const useTeamTasks = (openOnly: boolean) => useReady(["team-tasks", openOnly], () => query("team.tasks", { open_only: openOnly }));
export const useTeamTask = (id: number | null) => {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["team-task", id], queryFn: () => query("team.task", { id: id ?? 0 }), enabled: ready && id !== null });
};
export const useNoteOnTask = () => useCommand(["team-task", "team-tasks"], (input: { id: number; text: string }) => command("team.note", input));
export const useCancelTask = () => useCommand(["team-task", "team-tasks", "agent-cards"], (input: { id: number }) => command("team.cancel", input));
export const usePauseTask = () => useCommand(["team-task", "team-tasks", "agent-cards", "jobs"], (input: { id: number }) => command("team.pause", input));
export const useResumeTask = () => useCommand(["team-task", "team-tasks", "agent-cards", "jobs"], (input: { id: number }) => command("team.resume", input));
export const useContinueTask = () => useCommand(["team-task", "team-tasks", "agent-cards", "jobs"], (input: { id: number; note: string }) => command("team.continue", input));
export const useRetryTask = () => useCommand(["team-task", "team-tasks", "agent-cards"], (input: { id: number }) => command("team.retry", input));

export const useAgentMap = () => useReady(["agent-map"], () => query("agents.map", {}));
export const useRuns = (agent?: string) => useReady(["runs", agent ?? null], () => query("runs.list", { limit: 30, agent }));
// The agent page (IL-2 to IL-9): its parts on a sample email, a part's versions, one run.
export const useAgentPreview = (agent: string, thread: number | null) => useReady(["agent-preview", agent, thread], () => query("agent.preview", { agent, thread }));
export const usePartVersions = (agent: string, part: "role" | "know-how") => useReady(["part-versions", agent, part], () => query("agent.partVersions", { agent, part }));
export const useEditPart = () => useCommand(["agent-preview", "part-versions"], (input: EditAgentPart) => command("agent.editPart", input));
export const useRestorePart = () => useCommand(["agent-preview", "part-versions"], (input: RestoreAgentPart) => command("agent.restorePart", input));
export const useRunView = (turn: number | null) => useQuery({ queryKey: ["run-view", turn], queryFn: () => query("run.view", { turn: turn as number }), enabled: turn !== null });
// Spends allowance, so only on a click (IL-6).
export const useTryAgent = () => useMutation({ mutationFn: (thread: number) => command("mailAgent.tryIt", { thread }) });
export const useSkills = () => useReady(["skills"], () => query("skills.list", {}));
export const useAddSkill = () => useCommand(["skills"], (input: { url?: string; text?: string }) => command("skills.add", input));
export const useDecideSkill = () => useCommand(["skills", "agent-cards"], (input: { id: number; approve: boolean }) => command("skills.decide", input));
export const useReapproveSkill = () => useCommand(["skills"], (input: { name: string }) => command("skills.reapprove", input));
export const useRemoveSkill = () => useCommand(["skills"], (input: { name: string }) => command("skills.remove", input));
export const usePlugins = () => useReady(["plugins"], () => query("plugins.list", {}));
/** The plugins that come with the app and bring an integration or an agent (Browser, Computer…). */
export const useBuiltInPlugins = () => useReady(["builtin-plugins"], () => query("plugins.builtIn", {}));
// One box for a link, a folder or pasted MCP settings: what it is gets worked out on the server.
export const useInstall = () => useCommand(["plugins", "skills", "connectors"], (input: { source: string }) => command("plugins.install", input));
export const useExportPlugin = () => useCommand([], (input: { name: string }) => command("plugins.export", input));
export const useRemovePlugin = () => useCommand(["plugins", "skills", "connectors"], (input: { name: string }) => command("plugins.remove", input));
/** On or off: a skill stays installed, but no agent is offered it while it's off. */
export const useSetSkillEnabled = () => useCommand(["skills", "plugins"], (input: { name: string; enabled: boolean }) => command("skills.setEnabled", input));
/** A plugin's switch: its skills and servers together. */
/** An agent's own switch on its plugin's page. */
export const useSetAgentEnabled = () => useCommand(["builtin-plugins", "plugins", "agent-cards"], (input: { id: string; enabled: boolean }) => command("agents.setEnabled", input));
export const useSetPluginEnabled = () => useCommand(["plugins", "skills", "connectors", "built-ins"], (input: { name: string; enabled: boolean }) => command("plugins.setEnabled", input));
/** A plugin's kept files, for its Files tab, and one file's text. */
/** The NexusAI guide, for Help and guide: the pages the agents read, names filled in. */
export const useGuide = () => useReady(["guide"], () => query("guide.pages", {}));
export const usePluginFiles = (name: string) => useReady(["plugin-files", name], () => query("plugins.files", { name }));
export function usePluginFile(name: string, path: string | null) {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["plugin-file", name, path], queryFn: () => query("plugins.file", { name, path: path ?? "" }), enabled: ready && Boolean(path) });
}

/** A name for an agent id, from its card. Ids are never shown, so a missing card shows nothing. */
export function useAgentName(): (id: string | null | undefined) => string {
  const cards = useAgentCards();
  const byId = new Map((cards.data?.cards ?? []).map((card) => [card.id, card.name]));
  return (id) => (id ? byId.get(id) ?? "" : "");
}
export const useRunMailAgent = () => useCommand(["sessions"], () => command("mailAgent.runNow", {}));
export const useContextSettings = () => useReady(["context"], () => query("context.get", {}));
export const useSaveContextSettings = () => useCommand(["context"], (input: ContextSettings) => command("context.save", input));
/** The budgets work gets when whoever gives it names none: set once, kept until changed. */
export const useBudgetSettings = () => useReady(["budgets"], () => query("budgets.get", {}));
export const useSaveBudgetSettings = () => useCommand(["budgets"], (input: BudgetSettings) => command("budgets.save", input));
export function useCompactSession() {
  const client = useQueryClient();
  return useGenerationCommand(async (id: string, trace: string) => {
    const result = await command("session.compact", { id }, trace);
    void client.invalidateQueries({ queryKey: ["session", id] });
    return result;
  });
}

export const useMarkTodaySeen = () => useMutation({ mutationFn: () => command("today.markSeen", {}) });
export const useTriggers = () => useReady(["triggers"], () => query("triggers.list", {}));
export const useSaveTrigger = () => useCommand(["triggers"], (input: SaveTrigger) => command("triggers.save", input));
export const useRemoveTrigger = () => useCommand(["triggers"], (id: string) => command("triggers.remove", { id }));
export const useJobs = () => useReady(["jobs"], () => query("jobs.list", {}));
export const useCockpit = () => useReady(["cockpit"], () => query("cockpit.view", {}));
export const useCockpitEvents = (filter: NonNullable<GetCockpitEvents["filter"]>) => useReady(["cockpit-events", filter], () => query("cockpit.events", { filter }));
// A check that finds nothing announces nothing, so one timer reads the list just after the next is due.
const AFTER_CHECK_MS = 5_000;
export function usePipelines() {
  const ready = useHomeReady();
  return useQuery({
    queryKey: ["pipelines"],
    queryFn: () => query("pipelines.list", {}),
    enabled: ready,
    refetchInterval: (found) => {
      const due = (found.state.data?.pipelines ?? []).flatMap((row) => (row.next_run ? [Date.parse(row.next_run)] : []));
      return due.length ? Math.max(Math.min(...due) - Date.now(), 0) + AFTER_CHECK_MS : false;
    },
  });
}
export const usePausePipeline = () => useCommand(["pipelines", "mail-status", "cockpit"], (input: { id: string; paused: boolean }) => command("pipelines.pause", input));
export const useStopPipeline = () => useCommand(["pipelines", "mail-status", "cockpit"], (id: string) => command("pipelines.stop", { id }));
export const usePipelineMore = () => useCommand(["pipelines", "mail-status", "cockpit"], (input: { id: string; count: number | null }) => command("pipelines.more", input));
export const useRunPipeline = () => useCommand(["pipelines"], (id: string) => command("pipelines.run", { id }));
export const useActivity = () => useReady(["activity"], () => query("activity.list", {}));
export const useUndo = () => useCommand(["activity"], (id: number) => command("activity.undo", { id }));

export const useStarterPrompts = () => useCommand(["memory"], () => command("prompts.useStarters", {}));
/** What the agents know about the person: one row each (docs/INTELLIGENCE_LAYER.md §5). */
export const useMemory = (filters: ListMemory = {}) => useReady(["memory", filters], () => query("memory.list", filters));
export const useSaveMemory = () => useCommand(["memory", "knowledge"], (input: SaveMemory) => command("memory.save", input));
export const useResolveMemory = () => useCommand(["memory", "knowledge"], (input: ResolveMemory) => command("memory.resolve", input));
export const useMemoryHistory = (id: number) => useReady(["memory-history", id], () => query("memory.history", { id }));
// shortcut: the latest 500 rows only, filtered in the page; page it in feedback.list when the log outgrows that.
export const useFeedback = () => useReady(["feedback"], () => query("feedback.list", { limit: 500 }));
// Undo a re-mark from the Feedback page: the field goes back as the AI had it, and nothing is learned (IL-39).
export const useUndoFeedback = () =>
  useCommand(["feedback", "threads", "thread"], (row: FeedbackRow) => {
    const field = (row.refs as Record<string, unknown> | undefined)?.field;
    const id = Number(row.target_id);
    if (field === "importance") return command("thread.setImportance", { id, importance: row.old as never, undo: true });
    if (field === "status") return command("thread.setStatus", { id, status: row.old as never, undo: true });
    return command("thread.setCategory", { id, category: typeof row.old === "string" ? row.old : null, undo: true });
  });
export const useRestoreMemory = () => useCommand(["memory", "memory-history", "knowledge"], (input: RestoreMemory) => command("memory.restore", input));

export const useThreadSummary = (id: number) => useReady(["summary", id], () => query("thread.summary", { id }));
/** Posty's pen in the composer: their words, changed one way, offered for them to take or leave. */
export const useRewrite = () => useMutation({ mutationFn: (input: RewriteText) => command("text.rewrite", input) });
export const useDraftReply = () => useGenerationCommand((id: number, trace: string) => command("thread.draftReply", { id }, trace));
export function useSummarize() {
  const client = useQueryClient();
  return useGenerationCommand(async (id: number, trace: string) => {
    const result = await command("thread.summarize", { id }, trace);
    client.setQueryData(["summary", id], result);
    return result;
  });
}
export const useThreadRuns = (thread: number, enabled: boolean) => useQuery({ queryKey: ["runs", thread], queryFn: () => query("triage.runs", { thread }), enabled, staleTime: 0 });
export const useTriageEstimate = () => useReady(["triage-estimate"], () => query("triage.estimate", {}));
export const useTriageExisting = () => useCommand(["triage-estimate", "jobs"], (confirm: boolean) => command("triage.existing", { confirm }));

/** What a chat shows of the sessions its agent started, and what came back from them. */
export const useSessionLines = (id: string) => useReady(["session-lines", id], () => query("session.lines", { id }));
export const useFilesMade = () => useReady(["session-files"], () => query("sessions.files", {}));
export const useSessionContext = (id: string) => useReady(["session-context", id], () => query("session.context", { id }));
export const useSetContext = () => useCommand(["session-context"], (input: { id: string; context: string[] }) => command("session.setContext", input as SetSessionContext));

export const useToolCatalog = () => useReady(["permissions", "catalog"], () => query("tools.catalog", {}));
export const useUsage = (period: "today" | "week" = "today") => useReady(["usage", period], () => query("usage.get", { period }));
export const useSetCap = () => useCommand(["usage"], (limit: { daily_cap: number; per_agent?: boolean }) => command("usage.setCap", limit));
export const useQuietHours = () => useReady(["quiet"], () => query("quietHours.get", {}));
export const useSaveQuietHours = () => useCommand(["quiet"], (input: QuietHours) => command("quietHours.save", input));
export const useSendChecks = () => useReady(["send-checks"], () => query("sendChecks.get", {}));
export const useSaveSendChecks = () => useCommand(["send-checks"], (input: SendCheckSettings) => command("sendChecks.save", input));
export const useGuardRules = () => useReady(["guard"], () => query("guard.rules", {}));
export const useSaveGuardRules = () => useCommand(["guard"], (input: GuardRules) => command("guard.save", input));
export const useTestGuard = () => useMutation({ mutationFn: (input: { rules: GuardRules["rules"]; sample: string }) => command("guard.test", input) });
export const useModelProvider = () => useReady(["model-provider"], () => query("models.provider", {}));
export const useSaveModelProvider = () => useCommand(["model-provider", "models"], (input: SaveModelProvider) => command("models.provider.save", input));
export const useListProviderModels = () => useMutation({ mutationFn: (input: ListProviderModels) => command("models.provider.listModels", input) });

/** Everything agents are waiting on the person for. The sidebar, the chat pill and Today all use it. */
/** What's live on each planner page, for the sidebar. */
export function usePlannerCounts(): Readonly<Record<string, number>> {
  const tasks = useTasks(false);
  const reminders = useReminders();
  const agents = useAgents();
  const now = localNow(Date.now());
  const todo = todoView(todosOf(tasks.data?.tasks ?? [], reminders.data?.reminders ?? [], now.slice(0, 10)), now).today.length;
  // Routines only count when one needs a look, so the number means something: none when all's well.
  const checks = useChecks();
  const failing = (checks.data?.checks ?? []).filter((check) => check.enabled !== false && check.state === "failing").length;
  const needsLook = (agents.data?.agents ?? []).filter((agent) => agent.state === "failed").length + failing;
  return { todo, schedules: needsLook };
}

/** The to-dos and reminders that belong to a matter, as "task:3" and "reminder:7": their matter
 *  shows them, with its own Accept and Decline. */
export function useMatterWork(): ReadonlySet<string> {
  const matters = useMatterList(true);
  return new Set((matters.data?.matters ?? []).flatMap((matter) => (matter.work ?? []).map((work) => `${work.kind}:${work.id}`)));
}

/** Everything waiting for the person's yes that isn't inside a matter (2026-11-29): an agent's
 *  questions, approvals, and suggestions with no matter (to-dos, reminders, folders). Memory
 *  suggestions aren't approvals: Posty asks about them in passing (decision 22).
 *  Suggestions inside a matter wait on the Matters page instead. */
export function useWaitingCount(): number {
  const channel = useChannel();
  const approvals = useApprovals();
  const tasks = useTasks(false);
  const reminders = useReminders();
  const categories = useCategories();
  const inMatter = useMatterWork();
  const prepared = usePrepared();
  // Suggested work, and work a later email shows done: both wait on the person's word.
  return (
    (channel.data?.messages ?? []).filter((message) => message.kind === "ask").length +
    (approvals.data?.approvals.length ?? 0) +
    (prepared.data?.messages.length ?? 0) +
    (tasks.data?.tasks ?? []).filter((task) => (task.proposed || task.looks_done) && !inMatter.has(`task:${task.id}`)).length +
    (reminders.data?.reminders ?? []).filter((reminder) => (reminder.proposed || reminder.looks_done) && !inMatter.has(`reminder:${reminder.id}`)).length +
    (categories.data?.categories ?? []).filter((category) => category.proposed).length
  );
}


export const useAgentQueue = () => useReady(["agent-queue"], () => query("agentQueue.get", {}));
export const useQueueAction = () => useCommand(["agent-queue", "cockpit", "jobs"], (input: QueueAction) => command("agentQueue.act", input));


export const useRetryLearning = () => useCommand(["knowledge", "mail-agent"], () => command("mailAgent.retryLearning",{}));


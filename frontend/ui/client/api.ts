import type { AttachToSession,
  LinkRead,
  ReadLink,
  PreviewAgent, GetPartVersions, PartVersions, EditAgentPart, RestoreAgentPart, GetRunView, RunView, TryAgent } from "./contracts.generated";
import type { ListRoutines, RestoreRoutine, RoutineDetail, RoutineId, RoutineList, SetRoutineEnabled, SetRoutineInputs } from "./contracts.generated";
import type { AgentMap, CheckId, CheckList, GetAgentMap, GetRunTree, ListChecks, ListRoutineRuns, ListRuns, RoutineRuns, RunAgain, RunList, RunSpan, SaveCheck, SeeAlerts, SetBuiltInRoutine } from "./contracts.generated";
import type { ExportData, ExportStarted, GetResources, Resources } from "./contracts.generated";
import type { ChatEntries, ChatThings, FindChatThings, ListChatEntries } from "./contracts.generated";
import type { EditQueued, GetSessionQueue, ListUnreadAnswers, QueueMessage, RemoveQueued, SessionQueue, UnreadAnswers } from "./contracts.generated";
import type { GetRoutineDay, ListWakeUps, RoutineDay, SaveRoutine, SaveWakeUp, SkipRoutine, WakeUp, WakeUpId, WakeUpList } from "./contracts.generated";
import type { DocumentLook, GetPageText, LookAtDocument, PageText, RemoveFolder, RenameFolder } from "./contracts.generated";
import type { GetSubjectTags, SubjectTags } from "./contracts.generated";
import type { HiddenFromAi, HideByRule, HideFromAi, HideFromAiPreview, HidePreview, UndoHide } from "./contracts.generated";
import type { ConnectMcpConnection, GetMcpSetup, McpSetup, ListMcpCalls, ListMcpConnections, McpCalls, McpConnection, McpConnectionAdded, McpConnections, PrepareMcpConnection, RemoveMcpConnection, UpdateMcpConnection } from "./contracts.generated";
import type { AddSkill, DecideSkill, ListSkills, SkillList, SkillName } from "./contracts.generated";
import type { AddBuiltIn, BuiltIns, CancelGitHubSignIn, GetBuiltIns, GetGitHubAccount, GitHubAccount, StartGitHubSignIn } from "./contracts.generated";
import type { ExportedPlugin, InstallResult, InstallSomething, ListPlugins, PluginList, PluginName } from "./contracts.generated";
import type { GetGuide, GetPluginFiles, Guide, PluginFile, PluginFiles, ReadPluginFile, SetPluginEnabled, SetSkillEnabled } from "./contracts.generated";
import type { CancelCliSignIn, GetProviders, OpenCliTerminal, ProviderList, SignOutCli, SaveDefaultModel, SendCliCode, SetAgentModel, StartCliSignIn } from "./contracts.generated";
import type { CancelTeamTask, CardList, GetTeamTask, ListCards, ListTeamTasks, NoteOnTeamTask, RenameAgent, ResetAgentName, RetryTeamTask, SetMascot, TeamTaskList, TeamTaskView } from "./contracts.generated";
import type { FilesMade, ListFilesMade, SessionLines } from "./contracts.generated";
import type { ContinueTeamTask, PauseTeamTask, ResumeTeamTask } from "./contracts.generated";
import type { GetMessageSummary, GetMessenger, MessengerPage, RetrySend, SetMessenger, MessageSummary, FoundMessages, GetRoom, ListRoomSessions, ListRooms, MarkRoomRead, OpenRoomSession, RoomList, RoomSession, RoomSessionList, RoomView, SearchMessages, SetRoom, SendToRoom, ForwardMessage, EditMessage, DeleteMessage, MessageDone, AskBeforeSending } from "./contracts.generated";
import type { MarkFolderRead } from "./contracts.generated";
import type { GetMailMe, GetNamedYou, MailMe, MePreview, NamedYouList, NotAboutMe, PreviewMe, PreviewRule, RuleMatches, RulePreview } from "./contracts.generated";
import type { CategoryRulePreview, ListMixedFolders, MixedFolders, PreviewCategoryRule, SplitFolders } from "./contracts.generated";
import type { AttachToMatter, CloseMatterItems, GetMatter, GetMatterEvents, GetMatterRelated, GetMattersBrief, GetMattersWeek, ListMatters, MatterAction, MatterDetail, MatterDone, MatterEvents, MatterList, MatterRelated, MattersBrief, MattersWeek, MergeMatters, ReopenMatterItems, UnlinkThread } from "./contracts.generated";
import type { MailOrganization, FinishMailLearning, MergeCategories, SortCategory, CategorySortEstimate } from "./contracts.generated";
import type { ApplyMailSort, FileSender, GetMailSort, MailSort, MailSortApplied, PrepareMailSort, SenderFiled, SkipMailSort } from "./contracts.generated";
import type {MemoryRow, ResolveMemory, MemoryHistory, MemoryVersions, RestoreMemory, UseStarters} from "./contracts.generated";
import type {GetAgentQueue, AgentQueue, QueueAction} from "./contracts.generated";
import type {
  GetGeneration,
  GenerationState,
  AgentRegistry,
  BriefReacted,
  ListAgents,
  ReactToBrief,
  TickBriefLine,
  AgentKnowledge,
  DecideMailSuggestion,
  GetAgentKnowledge,
  ListMailSuggestions,
  MailPreview,
  MailSuggestionList,
  PreviewMail,
  ReadMoreMail,
  SetThreadImportance,
  SetSenderImages,
  DismissChecklist,
  DownloadModel,
  GetSemanticStatus,
  ImportModel,
  ModelName,
  ReadDocumentAgain,
  SaveSemanticSettings,
  SemanticStatus,
  ReorderCategories,
  UpdateCategory,
  DecideApprovals,
  AnswerSession,
  CategoryList,
  CategoryName,
  CategorySaved,
  DecideCategory,
  DecidePriority,
  DraftThreadReply,
  RewriteText,
  RewrittenText,
  DraftedReply,
  GetToolCatalog,
  ListCategories,
  SaveCategory,
  ToolCatalog,
  ActivityList,
  ChannelList,
  CheckDraft,
  DismissChannel,
  GetGuardRules,
  GetModelProvider,
  GetQuietHours,
  GetSendChecks,
  GetThreadRuns,
  GetToday,
  GetUsage,
  GuardRules,
  GuardTestResult,
  JobList,
  ListActivity,
  ListChannel,
  ListJobs,
  ListMemory, ListFeedback, FeedbackList,
  ListProviderModels,
  ListReminders,
  ListSchedules,
  ListTasks,
  MemoryList,
  ModelProviderView,
  PlannerDone,
  QuietHours,
  ReminderAction,
  ReminderList,
  RemoveSchedule,
  RespondChannel,
  RunSchedule,
  SaveMemory,
  SaveModelProvider,
  SaveReminder,
  SaveTask,
  Schedule,
  ScheduleList,
  SendCheckResult,
  SendCheckSettings,
  SessionContext,
  SetDailyCap,
  SetDefaults,
  AddConnector,
  GetTriggers,
  ProbeServer,
  RemoveTrigger,
  SaveTrigger,
  ServerProbe,
  TriggerList,
  MarkTodaySeen,
  DocumentReader,
  HomeFolder,
  ListHomeFolder,
  ReadDocument,
  DetectModels,
  ModelDetection,
  RebuildIndex,
  ChooseVersion,
  Connectors,
  ConnectorAction,
  ConnectorTest,
  FindPst,
  GetConnectors,
  GetMailPresets,
  GetPstSearch,
  MailPresets,
  PstSearchStatus,
  PstUploadStarted,
  SetConnectorEnabled,
  StartPstUpload,
  TestConnector,
  Cockpit,
  CockpitEvents,
  GetCockpit,
  GetCockpitEvents,
  CompactResult,
  ContextSettings,
  GetContextSettings,
  GetBudgetSettings,
  BudgetSettings,
  GetMailAgentSettings,
  MailAgentRun,
  MailAgentSettings,
  RunMailAgent,
  RateMessage,
  SetSessionContext,
  SetSessionModel,
  ChatChoice,
  GetChatChoice,
  SnoozeReminder,
  SummarizeThread,
  TaskAction,
  PlanTask,
  ChangeStep,
  HandTask,
  StartTask,
  SendMessages,
  ChangeMessage,
  MessageAction,
  GetTask,
  Task,
  ListSetUp,
  ListPrepared,
  PreparedMessages,
  SaveTodo,
  HabitList,
  ListHabits,
  RemoveHabit,
  SaveHabit,
  StepHabit,
  TodoDone,
  FinishTodo,
  PinTodos,
  ListTodoPins,
  TodoPins,
  TaskList,
  TestGuardRules,
  ThreadRuns,
  ThreadSummary,
  TodayView,
  TriageEstimate,
  TriageExisting,
  UndoActivity,
  UsageView,
  AgentDone,
  ApprovalList,
  CreateSession,
  DecideApproval,
  GetModelCall,
  GetRawReplies,
  GetBuiltInPlugins,
  BuiltInPlugins,
  SetAgentEnabled,
  GetPermissions,
  ListApprovals,
  ListSessions,
  ModelCallView,
  RawReplies,
  Permissions,
  PinSession,
  RenameSession,
  SessionAction,
  SessionList,
  SessionRow,
  SessionView,
  AddPstImport,
  DocumentDone,
  DocumentLibrary,
  DocumentPreview,
  GetDocument,
  GetPanelBoard,
  GetPanelResults,
  GetPstImports,
  ListDocuments,
  PanelBoard,
  PanelResults,
  PstImportAction,
  PstImports,
  RemoveDocument,
  ResetPanelBoard,
  SaveFolders,
  UpdateDocument,
  Draft,
  DraftList,
  GetMailAccounts,
  GetMailStatus,
  GetRules,
  GetThread,
  ListDrafts,
  ListThreads,
  MailAccounts,
  MailDone,
  MailStatus,
  MailTestResult,
  MoveThread,
  ThreadInInbox,
  ThreadToInbox,
  RemoveDraft,
  RemoveMailAccount,
  ReplyContext,
  ForwardContext,
  SuggestRecipients,
  RecipientSuggestions,
  ReplyDraft,
  RuleSet,
  SaveMailAccount,
  SearchMail,
  SearchResults,
  SendDraft,
  SetThreadCategory,
  SetThreadFlag,
  SetThreadRead,
  SetThreadStatus,
  TestMailAccount,
  ThreadList,
  ThreadView,
  ApiError,
  AvailableModels,
  CancelModelLogin,
  CheckNetwork,
  Diagnostics,
  DisconnectModel,
  EventLog,
  EventLogQuery,
  FinishOnboarding,
  GetDiagnostics,
  GetModelStatus,
  GetOnboarding,
  GetProfile,
  GetSettings,
  GetSidebar,
  GetTrace,
  ListModels,
  ListNotifications,
  LogLines,
  MarkNotificationsRead,
  ClearNotifications,
  NotificationsCleared,
  RestoreNotifications,
  MuteNotifications,
  ModelReply,
  ModelStatus,
  NetworkChecks,
  NotificationList,
  NotificationsChanged,
  OnboardingState,
  Profile,
  ResetSidebar,
  SearchLogs,
  SelectModel,
  SetOnboardingStep,
  Settings,
  SidebarLayout,
  StartModelLogin,
  TestModel,
  TraceView,
  UpdateSettings, ListPipelines, PausePipeline, PipelineList, RunPipeline, StopHistory, GetMoreMail, SetNeverDelete, ChangeThreadFolder, ChangeThreadCategory, PipelineMore, ListMailFolders, MailFolders } from "./contracts.generated";
import { t } from "@/ui/strings";

interface Commands {
  "settings.update": [UpdateSettings, Settings];
  "models.login.start": [StartModelLogin, ModelStatus];
  "models.login.cancel": [CancelModelLogin, ModelStatus];
  "models.disconnect": [DisconnectModel, ModelStatus];
  "models.select": [SelectModel, ModelStatus];
  "models.test": [TestModel, ModelReply];
  "models.default.save": [SaveDefaultModel, ProviderList];
  "models.cli.signIn": [StartCliSignIn, ProviderList];
  "models.cli.code": [SendCliCode, ProviderList];
  "models.cli.cancel": [CancelCliSignIn, ProviderList];
  "models.cli.terminal": [OpenCliTerminal, ProviderList];
  "models.cli.signOut": [SignOutCli, ProviderList];
  "agent.setModel": [SetAgentModel, CardList];
  "onboarding.setStep": [SetOnboardingStep, OnboardingState];
  "onboarding.finish": [FinishOnboarding, OnboardingState];
  "profile.update": [Profile, Profile];
  "sidebar.update": [SidebarLayout, SidebarLayout];
  "sidebar.reset": [ResetSidebar, SidebarLayout];
  "notifications.markRead": [MarkNotificationsRead, NotificationsChanged];
  "notifications.clear": [ClearNotifications, NotificationsCleared];
  "notifications.restore": [RestoreNotifications, NotificationsChanged];
  "notifications.mute": [MuteNotifications, NotificationsChanged];
  "network.check": [CheckNetwork, NetworkChecks];
  "data.export": [ExportData, ExportStarted];
  "mail.accounts.test": [TestMailAccount, MailTestResult];
  "mail.history.stop": [StopHistory, MailStatus];
  "mail.history.more": [GetMoreMail, MailStatus];
  "mail.sync.neverDelete": [SetNeverDelete, MailStatus];
  "mail.images.sender": [SetSenderImages, MailDone];
  "thread.addToFolder": [ChangeThreadFolder, MailDone];
  "thread.removeFromFolder": [ChangeThreadFolder, MailDone];
  "thread.addCategory": [ChangeThreadCategory, MailDone];
  "thread.removeCategory": [ChangeThreadCategory, MailDone];
  "pipelines.stop": [RunPipeline, PipelineList];
  "pipelines.more": [PipelineMore, PipelineList];
  "pipelines.pause": [PausePipeline, PipelineList];
  "pipelines.run": [RunPipeline, PipelineList];
  "mail.accounts.save": [SaveMailAccount, MailAccounts];
  "mail.accounts.remove": [RemoveMailAccount, MailAccounts];
  "thread.setRead": [SetThreadRead, MailDone];
  "mail.markFolderRead": [MarkFolderRead, MailDone];
  "thread.setFlag": [SetThreadFlag, MailDone];
  "thread.move": [MoveThread, MailDone];
  "thread.toInbox": [ThreadToInbox, ThreadInInbox];
  "mail.hide": [HideFromAi, HiddenFromAi];
  "mail.hide.undo": [UndoHide, MailDone];
  "mail.hide.rule": [HideByRule, HiddenFromAi];
  "thread.setStatus": [SetThreadStatus, MailDone];
  "thread.setImportance": [SetThreadImportance, MailDone];
  "thread.setCategory": [SetThreadCategory, MailDone];
  "rules.save": [RuleSet, RuleSet];
  "me.save": [MailMe, MailMe];
  "me.notAboutMe": [NotAboutMe, MailMe];
  "drafts.save": [Draft, Draft];
  "drafts.remove": [RemoveDraft, MailDone];
  "mail.send": [SendDraft, MailDone];
  "documents.update": [UpdateDocument, DocumentDone];
  "documents.saveFolders": [SaveFolders, DocumentDone];
  "documents.renameFolder": [RenameFolder, DocumentDone];
  "documents.removeFolder": [RemoveFolder, DocumentDone];
  "documents.remove": [RemoveDocument, DocumentDone];
  "documents.readAgain": [ReadDocumentAgain, DocumentDone];
  "semantic.download": [DownloadModel, SemanticStatus];
  "semantic.cancel": [ModelName, SemanticStatus];
  "semantic.remove": [ModelName, SemanticStatus];
  "semantic.setActive": [ModelName, SemanticStatus];
  "semantic.saveSettings": [SaveSemanticSettings, SemanticStatus];
  "semantic.importFiles": [ImportModel, SemanticStatus];
  "onboarding.dismissChecklist": [DismissChecklist, OnboardingState];
  "pst.add": [AddPstImport, PstImports];
  "pst.pause": [PstImportAction, PstImports];
  "pst.resume": [PstImportAction, PstImports];
  "pst.stop": [PstImportAction, PstImports];
  "pst.restart": [PstImportAction, PstImports];
  "panels.saveBoard": [PanelBoard, PanelBoard];
  "panels.reset": [ResetPanelBoard, PanelBoard];
  "session.create": [CreateSession, SessionRow];
  "session.stop": [SessionAction, AgentDone];
  "session.queue.add": [QueueMessage, SessionQueue];
  "session.queue.edit": [EditQueued, SessionQueue];
  "session.queue.remove": [RemoveQueued, SessionQueue];
  "session.queue.sendNow": [SessionAction, AgentDone];
  "wakeups.cancel": [WakeUpId, AgentDone];
  "wakeups.undo": [WakeUpId, AgentDone];
  "wakeups.runNow": [WakeUpId, AgentDone];
  "wakeups.save": [SaveWakeUp, AgentDone];
  "wakeups.seen": [WakeUpId, AgentDone];
  "session.seen": [SessionAction, AgentDone];
  "session.rename": [RenameSession, AgentDone];
  "session.pin": [PinSession, AgentDone];
  "session.archive": [SessionAction, AgentDone];
  "session.delete": [SessionAction, AgentDone];
  "approvals.decide": [DecideApproval, AgentDone];
  "approvals.decideMany": [DecideApprovals, AgentDone];
  "permissions.save": [Permissions, Permissions];
  "session.answer": [AnswerSession, AgentDone];
  "categories.save": [SaveCategory, CategorySaved];
  "categories.remove": [CategoryName, CategoryList];
  "categories.update": [UpdateCategory, CategoryList];
  "categories.merge": [MergeCategories, CategoryList];
  "categories.sort": [SortCategory, CategorySortEstimate];
  "mail.learning.finish": [FinishMailLearning, MailOrganization];
  "mail.sort.prepare": [PrepareMailSort, MailSort];
  "mail.sort.apply": [ApplyMailSort, MailSortApplied];
  "mail.sender.file": [FileSender, SenderFiled];
  "mail.sort.skip": [SkipMailSort, MailSort];
  "categories.reorder": [ReorderCategories, CategoryList];
  "categories.decide": [DecideCategory, CategoryList];
  "categories.decidePriority": [DecidePriority, CategoryList];
  "categories.split": [SplitFolders, CategoryList];
  "thread.draftReply": [DraftThreadReply, DraftedReply];
  "text.rewrite": [RewriteText, RewrittenText];
  "channel.respond": [RespondChannel, AgentDone];
  "channel.dismiss": [DismissChannel, AgentDone];
  "agent.rename": [RenameAgent, CardList];
  "agent.resetName": [ResetAgentName, CardList];
  "agent.setMascot": [SetMascot, CardList];
  "team.note": [NoteOnTeamTask, TeamTaskView];
  "team.cancel": [CancelTeamTask, TeamTaskView];
  "team.retry": [RetryTeamTask, TeamTaskView];
  "team.pause": [PauseTeamTask, TeamTaskView];
  "team.resume": [ResumeTeamTask, TeamTaskView];
  "team.continue": [ContinueTeamTask, TeamTaskView];
  "messages.read": [MarkRoomRead, RoomView];
  "messages.room.set": [SetRoom, RoomView];
  "messages.askAgain": [AskBeforeSending, RoomSessionList];
  "messages.send": [SendToRoom, MessageDone];
  "messages.forward": [ForwardMessage, MessageDone];
  "messages.edit": [EditMessage, MessageDone];
  "messages.delete": [DeleteMessage, MessageDone];
  "messages.messenger.set": [SetMessenger, MessengerPage];
  "messages.outbox.retry": [RetrySend, MessengerPage];
  "messages.roomSession": [OpenRoomSession, RoomSession];
  "skills.add": [AddSkill, SkillList];
  "skills.decide": [DecideSkill, SkillList];
  "skills.reapprove": [SkillName, SkillList];
  "skills.remove": [SkillName, SkillList];
  "skills.setEnabled": [SetSkillEnabled, SkillList];
  "plugins.setEnabled": [SetPluginEnabled, PluginList];
  "agents.setEnabled": [SetAgentEnabled, BuiltInPlugins];
  "plugins.install": [InstallSomething, InstallResult];
  "plugins.export": [PluginName, ExportedPlugin];
  "plugins.remove": [PluginName, PluginList];
  "monitor.seen": [SeeAlerts, AgentDone];
  "tasks.save": [SaveTask, PlannerDone];
  "tasks.remove": [TaskAction, PlannerDone];
  "tasks.plan": [PlanTask, PlannerDone];
  "tasks.step": [ChangeStep, PlannerDone];
  "tasks.hand": [HandTask, PlannerDone];
  "tasks.restore": [TaskAction, PlannerDone];
  "tasks.start": [StartTask, PlannerDone];
  "tasks.send": [SendMessages, PlannerDone];
  "tasks.message": [ChangeMessage, PlannerDone];
  "tasks.dontSend": [MessageAction, PlannerDone];
  "todos.save": [SaveTodo, TodoDone];
  "habits.save": [SaveHabit, PlannerDone];
  "habits.step": [StepHabit, PlannerDone];
  "habits.remove": [RemoveHabit, PlannerDone];
  "todos.done": [FinishTodo, TodoDone];
  "todos.pin": [PinTodos, PlannerDone];
  "reminders.save": [SaveReminder, PlannerDone];
  "reminders.snooze": [SnoozeReminder, PlannerDone];
  "reminders.remove": [ReminderAction, PlannerDone];
  "schedules.save": [Schedule, ScheduleList];
  "schedules.remove": [RemoveSchedule, ScheduleList];
  "schedules.runNow": [RunSchedule, AgentDone];
  "schedules.setDefaults": [SetDefaults, ScheduleList];
  "schedules.setBuiltIn": [SetBuiltInRoutine, ScheduleList];
  "checks.save": [SaveCheck, CheckList];
  "checks.remove": [CheckId, CheckList];
  "checks.run": [CheckId, CheckList];
  "routines.runAgain": [RunAgain, AgentDone];
  "routines.keep": [RoutineId, RoutineList];
  "routines.remove": [RoutineId, RoutineList];
  "routines.setEnabled": [SetRoutineEnabled, RoutineList];
  "routines.setInputs": [SetRoutineInputs, RoutineDetail];
  "routines.restore": [RestoreRoutine, RoutineDetail];
  "routines.seen": [RoutineId, AgentDone];
  "routines.runNow": [RoutineId, AgentDone];
  "routines.save": [SaveRoutine, RoutineDetail];
  "routines.skipNext": [SkipRoutine, RoutineList];
  "activity.undo": [UndoActivity, AgentDone];
  "agentQueue.act": [QueueAction, AgentDone];
  "mailAgent.retryLearning": [GetMailAgentSettings, AgentDone];
  "prompts.useStarters": [UseStarters, AgentDone];
  "memory.resolve": [ResolveMemory, MemoryRow];
  "memory.restore": [RestoreMemory, MemoryRow];
  "memory.save": [SaveMemory, MemoryRow];
  "thread.summarize": [SummarizeThread, ThreadSummary];
  "triage.existing": [TriageExisting, TriageEstimate];
  "session.setContext": [SetSessionContext, AgentDone];
  "session.attach": [AttachToSession, SessionContext];
  "chat.readLink": [ReadLink, LinkRead];
  "session.setModel": [SetSessionModel, AgentDone];
  "chat.choice.save": [ChatChoice, ChatChoice];
  "mail.accounts.probe": [ProbeServer, ServerProbe];
  "triggers.save": [SaveTrigger, TriggerList];
  "triggers.remove": [RemoveTrigger, TriggerList];
  "today.markSeen": [MarkTodaySeen, AgentDone];
  "matters.done": [MatterAction, MatterDone];
  "matters.reopen": [MatterAction, AgentDone];
  "matters.dismiss": [MatterAction, MatterDone];
  "matters.undismiss": [MatterAction, AgentDone];
  "matters.unlink": [UnlinkThread, MatterDone];
  "matters.closeItems": [CloseMatterItems, MatterDone];
  "matters.reopenItems": [ReopenMatterItems, MatterDone];
  "matters.merge": [MergeMatters, MatterDone];
  "matters.unmerge": [MatterAction, MatterDone];
  "matters.attach": [AttachToMatter, MatterDone];
  "semantic.rebuild": [RebuildIndex, SemanticStatus];
  "connectors.test": [TestConnector, ConnectorTest];
  "mcp.connect": [ConnectMcpConnection, McpConnectionAdded];
  "mcp.prepare": [PrepareMcpConnection, McpConnection];
  "mcp.update": [UpdateMcpConnection, McpConnection];
  "mcp.remove": [RemoveMcpConnection, McpConnections];
  "connectors.add": [AddConnector, Connectors];
  "integrations.addBuiltIn": [AddBuiltIn, BuiltIns];
  "integrations.githubSignIn.start": [StartGitHubSignIn, GitHubAccount];
  "integrations.githubSignIn.cancel": [CancelGitHubSignIn, GitHubAccount];
  "connectors.refresh": [ConnectorAction, Connectors];
  "connectors.approve": [ConnectorAction, Connectors];
  "connectors.remove": [ConnectorAction, Connectors];
  "connectors.setEnabled": [SetConnectorEnabled, Connectors];
  "pst.find": [FindPst, PstSearchStatus];
  "pst.findStop": [GetPstSearch, PstSearchStatus];
  "pst.uploadStart": [StartPstUpload, PstUploadStarted];
  "session.compact": [SessionAction, CompactResult];
  "mailAgent.save": [MailAgentSettings, MailAgentSettings];
  "agent.editPart": [EditAgentPart, PartVersions];
  "agent.restorePart": [RestoreAgentPart, PartVersions];
  "mailAgent.tryIt": [TryAgent, RunView];
  "mailAgent.runNow": [RunMailAgent, MailAgentRun];
  "mailAgent.readMore": [ReadMoreMail, AgentDone];
  "brief.react": [ReactToBrief, BriefReacted];
  "brief.tick": [TickBriefLine, AgentDone];
  "suggestions.decide": [DecideMailSuggestion, AgentDone];
  "context.save": [ContextSettings, ContextSettings];
  "budgets.save": [BudgetSettings, BudgetSettings];
  "session.chooseVersion": [ChooseVersion, SessionView];
  "message.rate": [RateMessage, AgentDone];
  "usage.setCap": [SetDailyCap, UsageView];
  "quietHours.save": [QuietHours, QuietHours];
  "sendChecks.save": [SendCheckSettings, SendCheckSettings];
  "guard.save": [GuardRules, GuardRules];
  "guard.test": [TestGuardRules, GuardTestResult];
  "models.provider.save": [SaveModelProvider, ModelProviderView];
  "models.provider.listModels": [ListProviderModels, AvailableModels];
}

interface Queries {
  "generation.get": [GetGeneration, GenerationState];
  "settings.get": [GetSettings, Settings];
  "models.status": [GetModelStatus, ModelStatus];
  "models.list": [ListModels, AvailableModels];
  "onboarding.state": [GetOnboarding, OnboardingState];
  "profile.get": [GetProfile, Profile];
  "sidebar.get": [GetSidebar, SidebarLayout];
  "notifications.list": [ListNotifications, NotificationList];
  "logs.search": [SearchLogs, LogLines];
  "trace.get": [GetTrace, TraceView];
  "diagnostics.get": [GetDiagnostics, Diagnostics];
  "system.resources": [GetResources, Resources];
  "mail.accounts": [GetMailAccounts, MailAccounts];
  "mail.status": [GetMailStatus, MailStatus];
  "mail.organization": [GetMailStatus, MailOrganization];
  "mail.sort.get": [GetMailSort, MailSort];
  "threads.list": [ListThreads, ThreadList];
  "thread.get": [GetThread, ThreadView];
  "rules.get": [GetRules, RuleSet];
  "rules.preview": [PreviewRule, RulePreview];
  "rules.matches": [PreviewRule, RuleMatches];
  "me.get": [GetMailMe, MailMe];
  "me.named": [GetNamedYou, NamedYouList];
  "me.preview": [PreviewMe, MePreview];
  "mail.hide.preview": [HidePreview, HideFromAiPreview];
  "drafts.list": [ListDrafts, DraftList];
  "mail.replyDraft": [ReplyContext, ReplyDraft];
  "mail.forwardDraft": [ForwardContext, ReplyDraft];
  "mail.suggestRecipients": [SuggestRecipients, RecipientSuggestions];
  "search.run": [SearchMail, SearchResults];
  "search.tags": [GetSubjectTags, SubjectTags];
  "semantic.status": [GetSemanticStatus, SemanticStatus];
  "documents.list": [ListDocuments, DocumentLibrary];
  "documents.get": [GetDocument, DocumentPreview];
  "documents.look": [LookAtDocument, DocumentLook];
  "documents.pageText": [GetPageText, PageText];
  "pst.imports": [GetPstImports, PstImports];
  "panels.board": [GetPanelBoard, PanelBoard];
  "panels.results": [GetPanelResults, PanelResults];
  "sessions.list": [ListSessions, SessionList];
  "semantic.detect": [DetectModels, ModelDetection];
  "homeFiles.list": [ListHomeFolder, HomeFolder];
  "documents.read": [ReadDocument, DocumentReader];
  "triggers.list": [GetTriggers, TriggerList];
  "mcp.connections": [ListMcpConnections, McpConnections];
  "mcp.calls": [ListMcpCalls, McpCalls];
  "mcp.setup": [GetMcpSetup, McpSetup];
  "connectors.list": [GetConnectors, Connectors];
  "integrations.builtIns": [GetBuiltIns, BuiltIns];
  "integrations.githubAccount": [GetGitHubAccount, GitHubAccount];
  "mail.presets": [GetMailPresets, MailPresets];
  "pst.search": [GetPstSearch, PstSearchStatus];
  "cockpit.view": [GetCockpit, Cockpit];
  "pipelines.list": [ListPipelines, PipelineList];
  "mail.folders": [ListMailFolders, MailFolders];
  "cockpit.events": [GetCockpitEvents, CockpitEvents];
  "mailAgent.get": [GetMailAgentSettings, MailAgentSettings];
  "mailAgent.knowledge": [GetAgentKnowledge, AgentKnowledge];
  "mailAgent.preview": [PreviewMail, MailPreview];
  "suggestions.list": [ListMailSuggestions, MailSuggestionList];
  "context.get": [GetContextSettings, ContextSettings];
  "budgets.get": [GetBudgetSettings, BudgetSettings];
  "session.get": [SessionAction, SessionView];
  "chat.choice": [GetChatChoice, ChatChoice];
  "wakeups.list": [ListWakeUps, WakeUpList];
  "wakeups.get": [WakeUpId, WakeUp];
  "session.queue": [GetSessionQueue, SessionQueue];
  "sessions.unread": [ListUnreadAnswers, UnreadAnswers];
  "chat.entries": [ListChatEntries, ChatEntries];
  "chat.things": [FindChatThings, ChatThings];
  "approvals.list": [ListApprovals, ApprovalList];
  "modelCall.get": [GetModelCall, ModelCallView];
  "modelReplies.get": [GetRawReplies, RawReplies];
  "permissions.get": [GetPermissions, Permissions];
  "tools.catalog": [GetToolCatalog, ToolCatalog];
  "categories.list": [ListCategories, CategoryList];
  "categories.preview": [PreviewCategoryRule, CategoryRulePreview];
  "categories.mixed": [ListMixedFolders, MixedFolders];
  "today.view": [GetToday, TodayView];
  "matters.brief": [GetMattersBrief, MattersBrief];
  "matters.week": [GetMattersWeek, MattersWeek];
  "matters.list": [ListMatters, MatterList];
  "matters.get": [GetMatter, MatterDetail];
  "matters.events": [GetMatterEvents, MatterEvents];
  "matters.related": [GetMatterRelated, MatterRelated];
  "channel.list": [ListChannel, ChannelList];
  "agents.registry": [ListAgents, AgentRegistry];
  "agents.cards": [ListCards, CardList];
  "team.tasks": [ListTeamTasks, TeamTaskList];
  "team.task": [GetTeamTask, TeamTaskView];
  "messages.rooms": [ListRooms, RoomList];
  "messages.summary": [GetMessageSummary, MessageSummary];
  "messages.messenger": [GetMessenger, MessengerPage];
  "messages.roomSessions": [ListRoomSessions, RoomSessionList];
  "messages.room": [GetRoom, RoomView];
  "messages.search": [SearchMessages, FoundMessages];
  "skills.list": [ListSkills, SkillList];
  "plugins.list": [ListPlugins, PluginList];
  "plugins.builtIn": [GetBuiltInPlugins, BuiltInPlugins];
  "guide.pages": [GetGuide, Guide];
  "plugins.files": [GetPluginFiles, PluginFiles];
  "plugins.file": [ReadPluginFile, PluginFile];
  "agents.map": [GetAgentMap, AgentMap];
  "runs.list": [ListRuns, RunList];
  "agent.preview": [PreviewAgent, MailPreview];
  "agent.partVersions": [GetPartVersions, PartVersions];
  "run.view": [GetRunView, RunView];
  "run.tree": [GetRunTree, RunSpan];
  "tasks.list": [ListTasks, TaskList];
  "tasks.get": [GetTask, Task];
  "tasks.setUp": [ListSetUp, TaskList];
  "tasks.prepared": [ListPrepared, PreparedMessages];
  "reminders.list": [ListReminders, ReminderList];
  "todos.pins": [ListTodoPins, TodoPins];
  "habits.list": [ListHabits, HabitList];
  "schedules.list": [ListSchedules, ScheduleList];
  "checks.list": [ListChecks, CheckList];
  "routines.runs": [ListRoutineRuns, RoutineRuns];
  "routines.list": [ListRoutines, RoutineList];
  "routines.get": [RoutineId, RoutineDetail];
  "routines.attention": [Record<string, never>, RoutineList];
  "routines.day": [GetRoutineDay, RoutineDay];
  "jobs.list": [ListJobs, JobList];
  "activity.list": [ListActivity, ActivityList];
  "agentQueue.get": [GetAgentQueue, AgentQueue];
  "memory.list": [ListMemory, MemoryList];
  "feedback.list": [ListFeedback, FeedbackList];
  "memory.history": [MemoryHistory, MemoryVersions];
  "thread.summary": [SummarizeThread, ThreadSummary];
  "triage.runs": [GetThreadRuns, ThreadRuns];
  "triage.estimate": [ListJobs, TriageEstimate];
  "session.context": [SessionAction, SessionContext];
  "session.lines": [SessionAction, SessionLines];
  "sessions.files": [ListFilesMade, FilesMade];
  "usage.get": [GetUsage, UsageView];
  "quietHours.get": [GetQuietHours, QuietHours];
  "sendChecks.get": [GetSendChecks, SendCheckSettings];
  "guard.rules": [GetGuardRules, GuardRules];
  "models.provider": [GetModelProvider, ModelProviderView];
  "models.providers": [GetProviders, ProviderList];
  "mail.checkSend": [CheckDraft, SendCheckResult];
}

export class ApiRequestError extends Error {
  constructor(readonly detail: ApiError) {
    super(detail.message);
  }
}

export async function post<T>(path: string, body: unknown, traceId?: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(traceId ? { "x-trace-id": traceId } : {}) },
      body: JSON.stringify(body ?? {}),
    });
  } catch {
    // The browser hides why, whether the server is down or the address was refused.
    throw new ApiRequestError({ code: "request.unreachable", message: t("error.unreachable") });
  }
  if (!response.ok) {
    const refusal = await response.json().catch(() => null);
    throw new ApiRequestError((refusal as ApiError | null) ?? { code: "request.failed", message: t("error.failed", { status: response.status }) });
  }
  return (await response.json()) as T;
}

export function command<K extends keyof Commands>(name: K, input: Commands[K][0], traceId?: string): Promise<Commands[K][1]> {
  return post(`/api/commands/${name}`, input, traceId);
}

export function query<K extends keyof Queries>(name: K, input: Queries[K][0]): Promise<Queries[K][1]> {
  return post(`/api/queries/${name}`, input);
}

export function eventLog(input: EventLogQuery): Promise<EventLog> {
  return post("/api/events/log", input);
}

export async function latestSeq(): Promise<number> {
  const response = await fetch("/api/health");
  const health = (await response.json()) as { latest_seq: number };
  return health.latest_seq;
}

export const EVENTS_URL = "/api/events";

"""Writes JSON Schema for every contract, which the frontend turns into TypeScript types."""

import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from nexusai.contracts import agent as agent_contracts
from nexusai.contracts import connectors as connectors_contracts
from nexusai.contracts import documents as documents_contracts
from nexusai.contracts import mail as mail_contracts
from nexusai.contracts import mcp as mcp_contracts
from nexusai.contracts import messages as messages_contracts
from nexusai.contracts import panels as panels_contracts
from nexusai.contracts import planner as planner_contracts
from nexusai.contracts import semantic as semantic_contracts
from nexusai.contracts.errors import ApiError
from nexusai.contracts.events import AppEvent, EventLog, EventLogQuery, FailedEvent
from nexusai.contracts.home import (
    BackupList,
    BackupRow,
    BrowseFolders,
    CheckHome,
    ChooseHome,
    FolderListing,
    HomeCheck,
    HomeStatus,
    RecoveryKeyView,
    ResetHome,
    RestoreBackup,
    UnlockHome,
)
from nexusai.contracts.models import (
    AvailableModel,
    AvailableModels,
    CancelCliSignIn,
    CancelModelLogin,
    CliSignIn,
    DisconnectModel,
    GetModelProvider,
    GetModelStatus,
    GetProviders,
    ListModels,
    ListProviderModels,
    ModelLogin,
    ModelProviderView,
    ModelReply,
    ModelsChanged,
    ModelStatus,
    OpenCliTerminal,
    ProviderList,
    ProviderRow,
    SaveDefaultModel,
    SaveModelProvider,
    SelectModel,
    SendCliCode,
    SignOutCli,
    StartCliSignIn,
    StartModelLogin,
    TestModel,
)
from nexusai.contracts.notifications import (
    ClearNotifications,
    ListNotifications,
    MarkNotificationsRead,
    MuteNotifications,
    Notification,
    NotificationList,
    NotificationRequested,
    NotificationsChanged,
    NotificationsCleared,
    RestoreNotifications,
)
from nexusai.contracts.onboarding import (
    DismissChecklist,
    FinishOnboarding,
    GetOnboarding,
    OnboardingChanged,
    OnboardingState,
    SetOnboardingStep,
)
from nexusai.contracts.settings import (
    GetProfile,
    GetSettings,
    GetSidebar,
    Profile,
    ProfileChanged,
    ResetSidebar,
    Settings,
    SettingsChanged,
    SidebarChanged,
    SidebarLayout,
    UpdateSettings,
)
from nexusai.contracts.system import (
    CheckNetwork,
    Diagnostics,
    ExportData,
    ExportStarted,
    GetDiagnostics,
    GetResources,
    GetTrace,
    LogLines,
    NetworkCheck,
    NetworkChecks,
    ResourcePart,
    Resources,
    SearchLogs,
    TraceView,
)

MAIL_MODELS: list[type[BaseModel]] = [
    value
    for module in (
        mail_contracts,
        documents_contracts,
        panels_contracts,
        agent_contracts,
        planner_contracts,
        semantic_contracts,
        connectors_contracts,
        messages_contracts,
        mcp_contracts,
    )
    for value in vars(module).values()
    if isinstance(value, type) and issubclass(value, BaseModel) and value is not BaseModel
]
MODELS: list[type[BaseModel]] = [
    *MAIL_MODELS,
    ApiError,
    AppEvent,
    EventLog,
    EventLogQuery,
    FailedEvent,
    GetSettings,
    Settings,
    SettingsChanged,
    UpdateSettings,
    AvailableModel,
    AvailableModels,
    CancelModelLogin,
    DisconnectModel,
    GetModelProvider,
    GetModelStatus,
    ListProviderModels,
    ModelProviderView,
    SaveModelProvider,
    GetProviders,
    CancelCliSignIn,
    CliSignIn,
    OpenCliTerminal,
    SignOutCli,
    SendCliCode,
    StartCliSignIn,
    ProviderList,
    ProviderRow,
    SaveDefaultModel,
    ListModels,
    ModelLogin,
    ModelReply,
    ModelsChanged,
    ModelStatus,
    SelectModel,
    StartModelLogin,
    TestModel,
    BrowseFolders,
    CheckHome,
    ChooseHome,
    FolderListing,
    HomeCheck,
    BackupList,
    BackupRow,
    RecoveryKeyView,
    ResetHome,
    RestoreBackup,
    UnlockHome,
    HomeStatus,
    FinishOnboarding,
    GetOnboarding,
    OnboardingChanged,
    OnboardingState,
    DismissChecklist,
    SetOnboardingStep,
    GetProfile,
    Profile,
    ProfileChanged,
    ClearNotifications,
    ListNotifications,
    MarkNotificationsRead,
    MuteNotifications,
    Notification,
    NotificationList,
    NotificationRequested,
    NotificationsChanged,
    NotificationsCleared,
    RestoreNotifications,
    GetSidebar,
    ResetSidebar,
    SidebarChanged,
    SidebarLayout,
    CheckNetwork,
    Diagnostics,
    ExportData,
    ExportStarted,
    GetDiagnostics,
    GetResources,
    ResourcePart,
    Resources,
    GetTrace,
    LogLines,
    NetworkCheck,
    NetworkChecks,
    SearchLogs,
    TraceView,
]


def main() -> None:
    schema: dict[str, Any] = {"title": "Contracts", "type": "object", "properties": {}, "$defs": {}}
    for model in MODELS:
        model_schema = model.model_json_schema(ref_template="#/$defs/{model}")
        schema["$defs"].update(model_schema.pop("$defs", {}))
        schema["$defs"][model.__name__] = model_schema
        schema["properties"][model.__name__] = {"$ref": f"#/$defs/{model.__name__}"}
    # A field's title names its type too. One called like a contract would take the contract's name.
    for definition in schema["$defs"].values():
        for field in definition.get("properties", {}).values():
            if field.get("title") in schema["$defs"]:
                del field["title"]
    Path(sys.argv[1]).write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

"""Messages from any messenger (SUBAGENTS_RESEARCH_MESSAGES_PLAN Part C): the source-agnostic
core. Plugins bring messages in through `messages.ingest` (a push call with the install token) or
as files in Home/messages/inbox/<source>/, watched without polling; replies go out through the
outbox, only for sources that can send and only after the person's approval."""

import json
import shutil
import threading
from pathlib import Path
from typing import Any

import structlog
from pydantic import ValidationError
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from nexusai.contracts.events import AppEvent
from nexusai.contracts.messages import (
    DeleteMessage,
    EditMessage,
    ForgetMessageSource,
    ForwardMessage,
    FoundMessages,
    GetMessageSummary,
    GetMessenger,
    GetRoom,
    IngestBatch,
    IngestResult,
    ListMessageSources,
    ListOutbox,
    ListRooms,
    MarkRoomRead,
    MessageDone,
    MessageSourceList,
    MessageSummary,
    MessengerPage,
    OutboxList,
    RetrySend,
    RoomList,
    RoomView,
    SaveMessageSource,
    SearchMessages,
    SendToRoom,
    SetMessenger,
    SetRoom,
)
from nexusai.kernel.module import CommandError, Context, Module
from nexusai.modules.messages import matrix, store

log = structlog.get_logger()
messages_module = Module(
    name="messages",
    migrations=[
        store.MIGRATION,
        store.ROOM_RULES_MIGRATION,
        matrix.MIGRATION,
        store.ROOM_DEFAULTS_MIGRATION,
        store.OUTBOX_WAIT_MIGRATION,
        store.OUTBOX_ECHO_MIGRATION,
        store.CONNECTED_MIGRATION,
        store.REPLY_RULES_MIGRATION,
        store.POSTY_READ_MIGRATION,
        matrix.DELETIONS_MIGRATION,
    ],
)
INBOX_SUFFIXES = {".json", ".jsonl"}
_watcher: InboxWatcher | None = None


@messages_module.command("messages.sources.save")
def save_source(command: SaveMessageSource, ctx: Context) -> MessageSourceList:
    store.save_source(ctx, command.source)
    if command.source.transport == "inbox":
        inbox_folder(ctx, command.source.id).mkdir(parents=True, exist_ok=True)
    return MessageSourceList(sources=store.sources(ctx.bus.db))


@messages_module.command("messages.sources.forget")
def forget_source(command: ForgetMessageSource, ctx: Context) -> MessageSourceList:
    store.forget_source(ctx, command.source)
    return MessageSourceList(sources=store.sources(ctx.bus.db))


@messages_module.query("messages.sources")
def list_sources(query: ListMessageSources, ctx: Context) -> MessageSourceList:
    return MessageSourceList(sources=store.sources(ctx.bus.db))


@messages_module.command("messages.ingest")
def ingest(command: IngestBatch, ctx: Context) -> IngestResult:
    """The push transport: a plugin's own process calls this on the local API."""
    if any(
        source.id == command.source and source.settings.get("matrix")
        for source in store.sources(ctx.bus.db)
    ):
        raise CommandError(
            "matrix.pull_only",
            "Matrix sources are imported from the authenticated sync connection.",
            409,
        )
    return store.ingest(ctx, command, "push")


@messages_module.query("messages.rooms")
def list_rooms(query: ListRooms, ctx: Context) -> RoomList:
    return RoomList(rooms=store.rooms(ctx.bus.db, query.active))


@messages_module.query("messages.room")
def get_room(query: GetRoom, ctx: Context) -> RoomView:
    return store.view(ctx.bus.db, query.id, query.before, query.limit, query.reach)


@messages_module.command("messages.read")
def mark_read(command: MarkRoomRead, ctx: Context) -> RoomView:
    store.mark_read(ctx, command.id)
    try:
        matrix.mark_read(ctx, command.id)
    except Exception as error:
        # Read here either way; Matrix hears it next time the room opens.
        log.warning("matrix_mark_read_failed", room=command.id, reason=type(error).__name__)
    return store.view(ctx.bus.db, command.id, None, 200)


@messages_module.command("messages.send")
def send_to_room(command: SendToRoom, ctx: Context) -> MessageDone:
    answered = None
    if command.reply_to is not None:
        answered = store.reply_target(
            ctx.bus.db, command.room, store.source_id(ctx.bus.db, command.reply_to)
        )
    store.queue_send(ctx, command.room, command.text, answered, by_person=True)
    return MessageDone()


@messages_module.command("messages.forward")
def forward_message(command: ForwardMessage, ctx: Context) -> MessageDone:
    matrix.forward(ctx, command.message, command.room, command.line)
    return MessageDone()


@messages_module.command("messages.edit")
def edit_message(command: EditMessage, ctx: Context) -> MessageDone:
    matrix.change(ctx, command.message, command.text)
    return MessageDone()


@messages_module.command("messages.delete")
def delete_message(command: DeleteMessage, ctx: Context) -> MessageDone:
    matrix.change(ctx, command.message, None)
    return MessageDone()


@messages_module.command("messages.room.set")
def set_room(command: SetRoom, ctx: Context) -> RoomView:
    store.set_room(
        ctx,
        command.id,
        command.pinned,
        command.posty,
        command.reset,
    )
    return store.view(ctx.bus.db, command.id, None, 200)


@messages_module.query("messages.search")
def search(query: SearchMessages, ctx: Context) -> FoundMessages:
    return FoundMessages(items=store.search(ctx.bus.db, query.query, query.room, query.limit))


@messages_module.query("messages.outbox")
def list_outbox(query: ListOutbox, ctx: Context) -> OutboxList:
    return OutboxList(items=store.outbox(ctx.bus.db, query.source))


# The inbox transport


def inbox_root(ctx: Context) -> Path:
    return ctx.config.home / "messages" / "inbox"


def inbox_folder(ctx: Context, source: str) -> Path:
    return inbox_root(ctx) / source


def read_file(ctx: Context, path: Path) -> None:
    """One file from a source's inbox folder: a JSON batch, or JSON Lines of batches. Each file is
    checked whole first, then moved to done/ or, with the reason beside it, failed/ and the person
    told. Plugins write `<name>.tmp` and rename it, so a file is never read half written."""
    source = path.parent.name
    if path.suffix not in INBOX_SUFFIXES or not path.is_file():
        return
    origin = f"inbox/{source}/{path.name}"
    try:
        text = path.read_text(encoding="utf-8")
        raw = (
            [json.loads(line) for line in text.splitlines() if line.strip()]
            if path.suffix == ".jsonl"
            else [json.loads(text)]
        )
        batches = [IngestBatch.model_validate(item) for item in raw]
        wrong = [batch.source for batch in batches if batch.source != source]
        if wrong:
            raise ValueError(f"it's in the {source} folder but says it's from {wrong[0]}")
        for batch in batches:
            store.check(ctx.bus.db, batch)
        for batch in batches:
            store.ingest(ctx, batch, origin)
    except (ValueError, ValidationError, CommandError, OSError) as error:
        reason = error.message if isinstance(error, CommandError) else str(error)
        log.warning("messages_inbox_failed", source=source, file=path.name)
        _move(path, "failed", reason)
        store.record_failure(ctx, source, origin, reason)
        return
    _move(path, "done", None)


def _move(path: Path, where: str, reason: str | None) -> None:
    folder = path.parent / where
    folder.mkdir(exist_ok=True)
    target = folder / path.name
    shutil.move(str(path), target)
    if reason:
        target.with_name(f"{target.name}.reason.txt").write_text(reason, encoding="utf-8")


class InboxWatcher(FileSystemEventHandler):
    """Reads files as they arrive (watchdog, no polling), one at a time."""

    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx
        self.lock = threading.Lock()
        self.observer: Any = Observer()

    def start(self) -> None:
        root = inbox_root(self.ctx)
        root.mkdir(parents=True, exist_ok=True)
        self.observer.schedule(self, str(root), recursive=True)
        self.observer.start()
        # What arrived while the app was closed.
        self.catch_up()

    def catch_up(self) -> None:
        root = inbox_root(self.ctx)
        for folder in sorted(p for p in root.iterdir() if p.is_dir()):
            for path in sorted(folder.iterdir()):
                self.read(path)

    def read(self, path: Path) -> None:
        # Only a source's own folder: done/ and failed/ are below it.
        if path.parent.parent != inbox_root(self.ctx):
            return
        with self.lock:
            if path.exists():
                read_file(self.ctx, path)

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.read(Path(str(event.src_path)))

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.read(Path(str(event.dest_path)))

    def stop(self) -> None:
        self.observer.stop()
        self.observer.join(timeout=5)


def start(ctx: Context) -> None:
    global _watcher
    _watcher = InboxWatcher(ctx)
    _watcher.start()


def stop() -> None:
    global _watcher
    if _watcher is not None:
        _watcher.stop()
        _watcher = None


messages_module.on_start.append(start)
messages_module.on_stop.append(stop)


@messages_module.on("message.outgoing", "messages.matrix_send")
def matrix_send(event: AppEvent, ctx: Context) -> None:
    matrix.deliver(ctx, event)


messages_module.on_start.append(matrix.start)
messages_module.on_stop.append(matrix.stop)


@messages_module.query("messages.messenger")
def get_messenger(query: GetMessenger, ctx: Context) -> MessengerPage:
    return matrix.page(ctx.bus.db)


@messages_module.command("messages.messenger.set")
def set_messenger(command: SetMessenger, ctx: Context) -> MessengerPage:
    matrix.set_messenger(ctx, command)
    return matrix.page(ctx.bus.db)


@messages_module.command("messages.outbox.retry")
def retry_send(command: RetrySend, ctx: Context) -> MessengerPage:
    store.retry_send(ctx, command.id)
    return matrix.page(ctx.bus.db)


@messages_module.query("messages.summary")
def message_summary(query: GetMessageSummary, ctx: Context) -> MessageSummary:
    return store.summary(ctx.bus.db)

from datetime import UTC, datetime
from typing import Any

from nexusai.contracts.events import AppEvent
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
from nexusai.kernel.database import Migration
from nexusai.kernel.module import Context, Module

notifications_module = Module(
    name="notifications",
    migrations=[
        Migration(
            "notifications_001",
            "CREATE TABLE notifications ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT NOT NULL, kind TEXT NOT NULL,"
            " title TEXT NOT NULL, detail TEXT NOT NULL, link TEXT,"
            " read INTEGER NOT NULL DEFAULT 0)",
        ),
        # Cleared ones are kept until Undo has passed, and then never listed again.
        Migration("notifications_002", "ALTER TABLE notifications ADD COLUMN cleared TEXT"),
        Migration(
            "notifications_003",
            "ALTER TABLE notifications ADD COLUMN about TEXT NOT NULL DEFAULT '';"
            " CREATE TABLE notification_mutes (about TEXT PRIMARY KEY)",
        ),
    ],
)
PAGE = 200
# News, not asks: an agent's progress, a rule match, a usage note, a routine's run. Everything
# else (urgent mail, Posty asking, mentions, reminders, overdue, problems) needs the person.
NEWS_KINDS = frozenset({"agent", "interview", "mail", "routine", "usage"})
UNREAD = "SELECT COUNT(*) FROM notifications WHERE read = 0 AND cleared IS NULL"


def _unread(ctx: Context) -> int:
    return int(ctx.bus.db.fetch_all(UNREAD.replace("COUNT(*)", "COUNT(*) AS n"))[0]["n"])


def _changed(work: Any, ctx: Context) -> int:
    unread = int(work.tx.execute(UNREAD).fetchone()[0])
    work.emit(
        "notifications.changed",
        NotificationsChanged(unread=unread).model_dump(),
        source=notifications_module.name,
        trace_id=ctx.trace_id,
    )
    return unread


def forget_link(work: Any, ctx: Context, link: str) -> None:
    """What it opened is gone: the notification stays, with nowhere to go."""
    if work.tx.execute(
        "UPDATE notifications SET link = NULL WHERE link = ? OR link LIKE ?", (link, f"{link}?%")
    ).rowcount:
        _changed(work, ctx)


@notifications_module.on("notification.requested", "notifications.store")
def store(event: AppEvent, ctx: Context) -> None:
    request = NotificationRequested.model_validate(event.payload)
    about = request.about.casefold()
    with ctx.bus.unit_of_work() as work:
        if (
            about
            and work.tx.execute(
                "SELECT 1 FROM notification_mutes WHERE about = ?", (about,)
            ).fetchone()
        ):
            return
        work.tx.execute(
            "INSERT INTO notifications (time, kind, title, detail, link, about)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                datetime.now(UTC).isoformat(),
                request.kind,
                request.title,
                request.detail,
                request.link,
                about,
            ),
        )
        # What the app shows, sounds and pops up for: kept, so a muted sender never gets this far.
        work.emit(
            "notification.added",
            {**request.model_dump(), "about": about},
            source=notifications_module.name,
            trace_id=event.trace_id,
            cause=event,
        )
        unread = work.tx.execute(UNREAD).fetchone()[0]
        work.emit(
            "notifications.changed",
            NotificationsChanged(unread=unread).model_dump(),
            source=notifications_module.name,
            trace_id=event.trace_id,
            cause=event,
        )


@notifications_module.query("notifications.list")
def list_notifications(query: ListNotifications, ctx: Context) -> NotificationList:
    where, params = ("AND kind = ?", (query.kind, PAGE)) if query.kind else ("", (PAGE,))
    rows = ctx.bus.db.fetch_all(
        f"SELECT * FROM notifications WHERE cleared IS NULL {where}"  # noqa: S608
        " ORDER BY id DESC LIMIT ?",
        params,
    )
    kinds = ctx.bus.db.fetch_all(
        "SELECT DISTINCT kind FROM notifications WHERE cleared IS NULL ORDER BY kind"
    )
    items = [
        Notification(
            **{**dict(row), "read": bool(row["read"])},
            needs_you=not row["read"] and row["kind"] not in NEWS_KINDS,
        )
        for row in rows
    ]
    news = ", ".join("?" * len(NEWS_KINDS))
    needs = ctx.bus.db.fetch_all(
        f"SELECT COUNT(*) AS n FROM notifications WHERE read = 0 AND cleared IS NULL"  # noqa: S608
        f" AND kind NOT IN ({news})",
        tuple(NEWS_KINDS),
    )[0]["n"]
    return NotificationList(
        items=items,
        unread=_unread(ctx),
        needs_you=int(needs),
        kinds=[row["kind"] for row in kinds],
    )


@notifications_module.command("notifications.markRead")
def mark_read(command: MarkNotificationsRead, ctx: Context) -> NotificationsChanged:
    with ctx.bus.unit_of_work() as work:
        if command.id is None:
            work.tx.execute("UPDATE notifications SET read = 1 WHERE read = 0")
        else:
            work.tx.execute("UPDATE notifications SET read = 1 WHERE id = ?", (command.id,))
        unread = _changed(work, ctx)
    return NotificationsChanged(unread=unread)


@notifications_module.command("notifications.mute")
def mute(command: MuteNotifications, ctx: Context) -> NotificationsChanged:
    about = command.about.casefold()
    with ctx.bus.unit_of_work() as work:
        if command.muted:
            work.tx.execute("INSERT OR IGNORE INTO notification_mutes (about) VALUES (?)", (about,))
            # What already came from them stops waiting on the person too.
            work.tx.execute("UPDATE notifications SET read = 1 WHERE about = ?", (about,))
        else:
            work.tx.execute("DELETE FROM notification_mutes WHERE about = ?", (about,))
        unread = _changed(work, ctx)
    return NotificationsChanged(unread=unread)


@notifications_module.command("notifications.clear")
def clear(command: ClearNotifications, ctx: Context) -> NotificationsCleared:
    where, params = ("AND kind = ?", (command.kind,)) if command.kind else ("", ())
    with ctx.bus.unit_of_work() as work:
        ids = [
            row[0]
            for row in work.tx.execute(
                f"SELECT id FROM notifications WHERE cleared IS NULL {where}",  # noqa: S608
                params,
            ).fetchall()
        ]
        work.tx.executemany(
            "UPDATE notifications SET cleared = ? WHERE id = ?",
            [(datetime.now(UTC).isoformat(), identifier) for identifier in ids],
        )
        unread = _changed(work, ctx)
    return NotificationsCleared(ids=ids, unread=unread)


@notifications_module.command("notifications.restore")
def restore(command: RestoreNotifications, ctx: Context) -> NotificationsChanged:
    with ctx.bus.unit_of_work() as work:
        work.tx.executemany(
            "UPDATE notifications SET cleared = NULL WHERE id = ?",
            [(identifier,) for identifier in command.ids],
        )
        unread = _changed(work, ctx)
    return NotificationsChanged(unread=unread)

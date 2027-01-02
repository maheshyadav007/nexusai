"""Settles whether something that came, a mail, a room message or a file, is what a wake-up or a
task's step waits for. One way for all of them.

What facts can settle, they settle at once: another room, another folder, the address that was
given, a name that's surely someone else's. For the rest the wait is only a description, and words
can't be matched: "art" is in "started" and not in "painting". So the model gets
one short question about it. What has to be asked about is kept in `wait_checks` first, once for
each thing that came, so a model that's away or a restart puts the question off and loses nothing."""

import json
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import PurePosixPath
from typing import Any

import structlog

from nexusai.contracts.agent import WaitFor
from nexusai.contracts.events import AppEvent
from nexusai.contracts.mail import RecipientSuggestions, SuggestRecipients
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import cards, gateway, signals, task_runs, waits, wakeups
from nexusai.modules.agent.gateway import Layer
from nexusai.modules.agent.prompt_data import untrusted
from nexusai.modules.agent.prompts_builder import packaged
from nexusai.modules.agent.providers import (
    Message,
    ModelContextExceeded,
    ModelFlagged,
    ModelResponseInvalid,
)
from nexusai.modules.documents import module as documents
from nexusai.modules.mail import mentions
from nexusai.modules.mail import module as mail
from nexusai.modules.messages import store
from nexusai.modules.planner import work

log = structlog.get_logger()
AGENT = "arrival-check"
MIGRATION = Migration(
    "agent_wait_checks_001",
    # What came and has to be asked about. A row stays a while after, so nothing is asked twice.
    """
CREATE TABLE wait_checks (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, ref TEXT NOT NULL, item TEXT NOT NULL,
  at TEXT NOT NULL, tries INTEGER NOT NULL DEFAULT 0, done INTEGER NOT NULL DEFAULT 0,
  UNIQUE (kind, ref));
CREATE INDEX wait_checks_open ON wait_checks (id) WHERE done = 0;
""",
)
KEPT = timedelta(days=14)
# Asked about in one question.
MOST_AT_ONCE = 10
TEXT_CHARS = 700
# Answers that couldn't be read, before it's taken as what was waited for.
MOST_TRIES = 3
MOST_RETRY_WAITS = 15


@dataclass
class Item:
    """One thing that came."""

    on: str
    ref: str
    # When it came, for waits set later.
    at: str
    urgent: bool = False
    thread: int | None = None
    address: str = ""
    sender: str = ""
    title: str = ""
    text: str = ""
    room: int | None = None
    # The messages it answers, by their source's ids.
    answers: list[str] = field(default_factory=list)
    folders: list[str] = field(default_factory=list)

    @property
    def kind(self) -> str:
        """Mail comes, and may later be judged urgent, which is news of its own."""
        return "urgent" if self.urgent else self.on


@dataclass(frozen=True)
class Waiting:
    wait: WaitFor
    since: str
    about: str
    wakeup: int | None = None
    task: int | None = None
    step: int | None = None


# What came


def _mail(db: Database, message: int, at: str, urgent: bool) -> Item | None:
    rows = db.fetch_all(
        "SELECT thread_id, from_addr, from_name, subject, clean_text, encrypted FROM messages WHERE id = ?",
        (message,),
    )
    if not rows:
        return None
    row = rows[0]
    return Item(
        "mail", str(message), at, urgent, row["thread_id"], str(row["from_addr"]), str(row["from_name"] or ""),
        str(row["subject"] or ""), "" if row["encrypted"] else str(row["clean_text"] or ""),
    )  # fmt: skip


def _message(db: Database, message: int, at: str) -> Item | None:
    rows = db.fetch_all(
        "SELECT * FROM chat_messages WHERE id = ? AND deleted_at IS NULL AND from_me = 0",
        (message,),
    )
    if not rows:
        return None
    row = rows[0]
    return Item(
        "message", str(message), at, address=str(row["sender_id"] or ""), sender=str(row["sender_name"] or ""),
        text=str(row["text"] or ""), room=row["room"],
        answers=[str(one) for one in (row["reply_to"], row["thread_root"]) if one],
    )  # fmt: skip


def _items(db: Database, event: AppEvent) -> list[Item]:
    given = event.payload
    if event.type in waits.MAIL_EVENTS:
        message = given.get("message_id")
        if message is None:
            rows = db.fetch_all(
                "SELECT id FROM messages WHERE thread_id = ? ORDER BY date DESC, id DESC LIMIT 1",
                (given.get("thread_id"),),
            )
            message = rows[0]["id"] if rows else 0
        found = [_mail(db, int(message), event.time, event.type == "mail.urgent")]
    elif event.type == "message.received":
        found = [_message(db, int(one), event.time) for one in given.get("new", [])]
    elif given.get("key") and given.get("changed"):
        # A file changed again is news again. Without a time, something else about it changed.
        key, changed = given["key"], given["changed"]
        folders = [str(one) for one in given.get("folders") or []]
        found = [Item("file", f"{key}@{changed}", changed, title=str(given.get("name", "")), folders=folders)]  # fmt: skip
    else:
        found = []
    return [item for item in found if item is not None]


def _kept(db: Database, row: Any) -> Item | None:
    """What a row stands for, as it is now. None once it's gone."""
    if row["kind"] == "message":
        return _message(db, int(row["ref"]), row["at"])
    if row["kind"] == "file":
        return Item(**json.loads(row["item"]))
    return _mail(db, int(row["ref"]), row["at"], row["kind"] == "urgent")


# What facts settle


def _names(text: str) -> list[set[str]]:
    """Whoever is named, "Ravi Kumar, Priya", each as the words of the name."""
    return [words for part in re.split(r"[,;]", text) if (words := set(work.key_of(part).split()))]


def _is_from(item: Item, sender: str) -> bool:
    if "@" in sender or ("." in sender and " " not in sender):
        return any(
            part.strip().casefold() in item.address.casefold()
            for part in re.split(r"[,;]", sender)
            if part.strip()
        )
    theirs = set(work.key_of(item.sender).split()) | {item.address.casefold().partition("@")[0]}
    return any(name <= theirs for name in _names(sender))


def _is_someone(ctx: Context, item: Item, sender: str) -> bool:
    """Whether the one who was named is known here, so mail from anyone else isn't from them."""
    if "@" in sender or ("." in sender and " " not in sender):
        return True
    if item.on == "message":
        rows = ctx.bus.db.fetch_all(
            "SELECT DISTINCT sender_name AS name FROM chat_messages WHERE room = ?", (item.room,)
        )
        known = [set(work.key_of(str(row["name"] or "")).split()) for row in rows]
    else:
        known = []
        for name in _names(sender):
            try:
                asked = SuggestRecipients(text=max(name, key=len))
                found = mail.suggest_recipients(asked, ctx)
            except CommandError, ValueError:
                return False
            assert isinstance(found, RecipientSuggestions)  # noqa: S101
            known += [set(work.key_of(person.name).split()) for person in found.people]
    return all(any(name <= one for one in known) for name in _names(sender))


def fits(ctx: Context, wait: WaitFor, item: Item) -> bool | None:
    """Whether it's what was waited for, by the facts alone. None when they can't tell."""
    db = ctx.bus.db
    if wait.on != item.on or wait.urgent != item.urgent:
        return False
    if item.on == "file":
        if wait.folder and not any(_inside(folder, wait.folder) for folder in item.folders):
            return False
        return None if wait.words else True
    if item.on == "message":
        if wait.room != item.room or not waits.posty_on(db, store.get_room(db, item.room or 0)):
            return False
        if wait.answer_to is not None:
            asked = db.fetch_all(
                "SELECT source_message_id AS id FROM chat_messages WHERE id = ?", (wait.answer_to,)
            )
            if not asked or asked[0]["id"] not in item.answers:
                return False
    if wait.mentions_me:
        me = mentions.load(ctx.config.home)
        if me is None or not mentions.named_in(item.text, item.address, me):
            return False
    described = bool(wait.words or wait.subject)
    # A direct message has one other person in it, however the messenger writes their name.
    direct = item.on == "message" and store.get_room(db, item.room or 0)["kind"] == "direct"
    if wait.sender and not direct and not _is_from(item, wait.sender):
        # Named, and it's from someone else. What's described can still come from them.
        return None if described or not _is_someone(ctx, item, wait.sender) else False
    return None if described else True


def _inside(folder: str, wanted: str) -> bool:
    """Whether a folder is the one named, or inside it."""
    here = [part.casefold() for part in PurePosixPath(folder.replace("\\", "/")).parts]
    want = [
        part.casefold() for part in PurePosixPath(wanted.replace("\\", "/")).parts if part != "/"
    ]
    return any(here[i : i + len(want)] == want for i in range(len(here))) if want else True


# Whoever waits


def _open(ctx: Context) -> list[Waiting]:
    return [
        *(Waiting(wait, since, about, wakeup=one) for one, wait, since, about in wakeups.waiting(ctx.bus.db)),
        *(Waiting(wait, since, about, task=one, step=step) for one, step, wait, since, about in task_runs.waiting(ctx)),
    ]  # fmt: skip


def _noted(db: Database, task: int, item: Item) -> bool:
    return bool(
        db.fetch_all(
            "SELECT 1 FROM task_answers WHERE task = ? AND kind = ? AND ref = ?",
            (task, item.on, item.ref),
        )
    )


def _tell(ctx: Context, runtime: Any, one: Waiting, item: Item) -> bool:
    if one.wakeup is not None:
        what = {"thread": item.thread} if item.on == "mail" else {"message": int(item.ref)}
        return wakeups.arrived(ctx, one.wakeup, f"{item.kind}:{item.ref}", what)
    found = (int(one.task or 0), None, one.step, item.on, item.ref, item.thread)
    return task_runs.arrived(ctx, runtime, [found])


def _by_facts(
    ctx: Context, runtime: Any, item: Item, waiting: list[Waiting]
) -> tuple[bool, list[Waiting]]:
    """Tells those it's surely for. Whether there was one, and those it may be for."""
    came, unsure = False, []
    for one in waiting:
        if datetime.fromisoformat(item.at) < datetime.fromisoformat(one.since):
            continue
        # An answer from someone the task wrote to is on it already.
        if one.task is not None and _noted(ctx.bus.db, one.task, item):
            continue
        fit = fits(ctx, one.wait, item)
        if fit:
            came = _tell(ctx, runtime, one, item) or came
        elif fit is None:
            unsure.append(one)
    return came, [o for o in unsure if o.task is None or not _noted(ctx.bus.db, o.task, item)]


def came(ctx: Context, runtime: Any, event: AppEvent) -> bool:
    """Something came. True when there's something to do about it: a run to start or a question to
    ask. With no runtime, as the app starts or stops, it's all looked at later."""
    db, waiting = ctx.bus.db, _open(ctx)
    if not waiting:
        return False
    any_came = False
    for item in _items(db, event):
        if runtime is None:
            unsure = [one for one in waiting if one.wait.on == item.on]
        else:
            told, unsure = _by_facts(ctx, runtime, item, waiting)
            any_came = told or any_came
        if unsure:
            kept = json.dumps(vars(item)) if item.on == "file" else "{}"
            with db.transaction() as tx:
                tx.execute(
                    "DELETE FROM wait_checks WHERE done = 1 AND at < ?",
                    ((datetime.now(UTC) - KEPT).isoformat(),),
                )
                tx.execute(
                    "INSERT OR IGNORE INTO wait_checks (kind, ref, item, at) VALUES (?, ?, ?, ?)",
                    (item.kind, item.ref, kept, item.at),
                )
            any_came = True
    return any_came


# The question


def _described(ctx: Context, item: Item, hidden: bool) -> str:
    if item.on == "file":
        where = f" in the folder {', '.join(item.folders)}" if item.folders else ""
        return f"A file named {item.title}{where}"
    if item.on == "message":
        room = store.get_room(ctx.bus.db, item.room or 0)["name"]
        return f"A message from {item.sender} in the room {room}:\n{item.text[:TEXT_CHARS]}"
    head = f"Mail from {item.sender} <{item.address}>\nSubject: {item.title}"
    # The words of a mail that's hidden from the AI aren't sent only to look at them.
    return head if hidden else f"{head}\n{item.text[:TEXT_CHARS]}"


def judge(ctx: Context, waiting: list[Waiting], items: list[Item]) -> list[set[int] | None]:
    """For each thing that came, which of the waits it could be, by position. None for one the
    answer left out or said something unreadable about."""
    hidden = signals.hidden_threads(ctx, [item.thread for item in items if item.thread])
    asked = "\n".join(
        f"{number}. {waits.describe(ctx.bus.db, one.wait)}. Needed to: {one.about[:200]}"
        for number, one in enumerate(waiting, 1)
    )
    letters = [chr(ord("A") + place) for place in range(len(items))]
    shown = "\n\n".join(
        f"{letter}. {_described(ctx, item, item.thread in hidden)}"
        for letter, item in zip(letters, items, strict=True)
    )
    result = gateway.call_model(
        ctx,
        agent=AGENT,
        session=None,
        layers=[Layer("What came", packaged("is-it-here.md"))],
        messages=[Message("user", f"Waiting for:\n{asked}\n\nCame:\n{untrusted(shown)}")],
        model_override=cards.model_of(ctx.bus.db, "mail"),
        effort="low",
    )
    said: dict[str, set[int]] = {}
    for line in result.text.splitlines():
        found = re.match(r"\W*([A-Z])\W*:\W*(none\b|\d[\d,;\s]*)", line, re.IGNORECASE)
        if found:
            numbers = {int(one) - 1 for one in re.findall(r"\d+", found[2])}
            said[found[1].upper()] = numbers & set(range(len(waiting)))
    return [said.get(letter) for letter in letters]


def is_it(ctx: Context, wait: WaitFor, about: str, source: str) -> bool:
    """Whether something that's here already, by its address (mail:12, room:3#40, doc:…), is what's
    waited for. When the model can't say, it isn't yet."""
    found = [one for one in _at(ctx, source) if one.on == wait.on]
    # Judged urgent or not, it's the same mail.
    fit = [(one, fits(ctx, wait.model_copy(update={"urgent": False}), one)) for one in found]
    if any(settled for _, settled in fit):
        return True
    unsure = [one for one, settled in fit if settled is None]
    if not unsure:
        return False
    try:
        return any(judge(ctx, [Waiting(wait, "", about)], unsure))
    except Exception as error:
        log.info("arrival_check_failed", why=type(error).__name__)
        return False


def _at(ctx: Context, source: str) -> list[Item]:
    db, now = ctx.bus.db, datetime.now(UTC).isoformat()
    kind, _, ref = source.strip("[] ").partition(":")
    numbers = [int(one) for one in re.findall(r"\d+", ref)]
    if kind in {"mail", "thread"} and numbers:
        rows = db.fetch_all(
            "SELECT id FROM messages WHERE thread_id = ? ORDER BY date DESC, id DESC LIMIT ?",
            (numbers[0], MOST_AT_ONCE),
        )
        return [one for row in rows if (one := _mail(db, row["id"], now, False)) is not None]
    if kind == "room" and numbers:
        # Without the message's number, the last few.
        shown = (
            [one.id for one in store.around(db, numbers[0], numbers[1], 0, 0)]
            if len(numbers) > 1
            else [
                row["id"]
                for row in db.fetch_all(
                    "SELECT id FROM chat_messages WHERE room = ? ORDER BY sent_at DESC, id DESC LIMIT ?",
                    (numbers[0], MOST_AT_ONCE),
                )
            ]
        )
        return [one for id in shown if (one := _message(db, id, now)) is not None]
    if kind == "doc" and ref:
        try:
            key = ref.partition("#")[0]
            folder = documents._folder_of(ctx, key)
            came = documents._came(ctx, key, folder, datetime.now(UTC))
        except CommandError, ValueError:
            return []
        return [Item("file", ref, now, title=came["name"], folders=came["folders"])]
    return []


class Checker:
    """Asks about what waits to be asked about, in a thread of its own, so nothing else waits for
    the model. `told` is called when it's through."""

    def __init__(self, ctx: Context, runtime: Any, told: Callable[[], None]) -> None:
        self.ctx, self.runtime, self.told = ctx, runtime, told
        self.stopping = threading.Event()
        self.thread: threading.Thread | None = None
        self.retry_at = 0.0
        self.away = 0

    def _rows(self) -> list[Any]:
        rows = self.ctx.bus.db.fetch_all(
            "SELECT * FROM wait_checks WHERE done = 0 ORDER BY tries, id LIMIT ?", (MOST_AT_ONCE,)
        )
        # One whose answer couldn't be read is asked about alone.
        return rows[:1] if rows and rows[0]["tries"] else [r for r in rows if not r["tries"]]

    def look_within(self, seconds: float) -> float:
        """How long until this needs another look, at most `seconds`."""
        if not self.retry_at:
            return seconds
        return min(seconds, max(self.retry_at - time.monotonic(), 0.05))

    def start(self) -> None:
        busy = self.thread is not None and self.thread.is_alive()
        if busy or self.stopping.is_set() or time.monotonic() < self.retry_at or not self._rows():
            return
        self.thread = threading.Thread(target=self._run, daemon=True, name="arrivals")
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(timeout=10)

    def _run(self) -> None:
        try:
            while not self.stopping.is_set() and (rows := self._rows()):
                self._look(rows)
                self.retry_at, self.away = 0.0, 0
        except Exception as error:
            # Kept as it is, and asked again later: nothing that came is lost.
            if self.stopping.is_set():
                return
            longer = min(2**self.away, MOST_RETRY_WAITS)
            self.retry_at = time.monotonic() + self.ctx.config.agent.triage_retry_seconds * longer
            self.away += 1
            log.info("arrival_check_put_off", why=type(error).__name__)
        self.told()

    def _look(self, rows: list[Any]) -> None:
        ctx, db = self.ctx, self.ctx.bus.db
        waiting = _open(ctx)
        asking: list[tuple[Any, Item, list[Waiting]]] = []
        over = []
        for row in rows:
            item = _kept(db, row)
            unsure = _by_facts(ctx, self.runtime, item, waiting)[1] if item is not None else []
            if item is not None and unsure:
                asking.append((row, item, unsure))
            else:
                over.append(row["id"])
        if asking:
            among = [one for one in waiting if any(one in unsure for _, _, unsure in asking)]
            try:
                answers = judge(ctx, among, [item for _, item, _ in asking])
            except ModelContextExceeded, ModelFlagged, ModelResponseInvalid:
                answers = [None] * len(asking)
            for (row, item, unsure), answer in zip(asking, answers, strict=True):
                if answer is None and row["tries"] + 1 < MOST_TRIES:
                    self._mark("tries = tries + 1", [row["id"]])
                    continue
                if answer is None:
                    log.info("arrival_check_unread", kind=item.kind)
                for one in unsure:
                    if answer is None or among.index(one) in answer:
                        _tell(ctx, self.runtime, one, item)
                over.append(row["id"])
        self._mark("done = 1", over)

    def _mark(self, change: str, rows: list[int]) -> None:
        with self.ctx.bus.db.transaction() as tx:
            tx.execute(
                f"UPDATE wait_checks SET {change} WHERE id IN (SELECT value FROM json_each(?))",  # noqa: S608
                (json.dumps(rows),),
            )

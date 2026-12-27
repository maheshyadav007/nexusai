"""What a chat shows of the sessions its agent started: one line when one starts, and one for
everything that comes back (a message, a question, a result, a failure).

One kind of record for Posty's tasks and for work given to another agent. The database writes it, in
the change it's about, so no way of starting, stopping or finishing work can leave it out, and a
reload shows what was there. The model never sees it: what the model is told goes in its own turn."""

from pathlib import Path
from typing import Any

from nexusai.contracts.agent import FileMade, FilesMade, SessionLine, SessionLines
from nexusai.kernel.database import Migration
from nexusai.kernel.module import Context

# Where a line stands. `turn` is the chat's turn it belongs to, none while the chat hasn't heard yet;
# `place` is the tool call it follows, or the start or the end of that turn.
START, END = "start", "end"


def _turn(chat: str) -> str:
    return f"(SELECT MAX(id) FROM agent_turns WHERE session = {chat} AND chosen = 1)"


def _place(chat: str, no_call: str) -> str:
    """After the last tool call of the turn that's open, or the end of one that's over."""
    return (
        "COALESCE((SELECT CASE WHEN t.closed THEN 'end' ELSE COALESCE((SELECT"
        " json_extract(p.part, '$.toolCallId') FROM agent_parts p WHERE p.turn = t.id AND"
        " json_extract(p.part, '$.type') = 'tool-input-available' ORDER BY p.id DESC LIMIT 1),"
        f" '{no_call}') END FROM agent_turns t WHERE t.id = {_turn(chat)}), 'end')"
    )


_NOW = "strftime('%Y-%m-%dT%H:%M:%f+00:00', 'now')"
_COLUMNS = "(chat, work, ref, kind, agent, session, title, text, time, turn, place)"
_AGENT_KIND = (
    "CASE {state} WHEN 'reported' THEN 'finished' WHEN 'input_required' THEN 'asked'"
    " WHEN 'canceled' THEN 'stopped' ELSE 'failed' END"
)
# A result, the question, or why it stopped.
_AGENT_TEXT = (
    "COALESCE(CASE {row}.state WHEN 'reported' THEN {row}.outcome WHEN 'input_required' THEN"
    " (SELECT text FROM agent_channel WHERE task = {row}.id AND kind = 'ask' ORDER BY id DESC LIMIT 1)"
    " ELSE COALESCE({row}.failure, {row}.verdict) END, '')"
)
# What a yes is asked for is what Posty found; anything else says itself.
_ASKS_YES = (
    "EXISTS (SELECT 1 FROM task_steps s WHERE s.task = {row}.id AND s.state != 'done'"
    " AND s.text = {row}.needs AND json_extract(s.waits_for, '$.on') = 'you')"
)
_TASK_ASKS = (
    f"CASE WHEN {_ASKS_YES} OR EXISTS (SELECT 1 FROM agent_sessions c WHERE c.id = {{row}}.chat"
    " AND c.status = 'waiting') THEN 'asked' ELSE 'failed' END"
)
_TASK_ASKS_TEXT = (
    f"CASE WHEN {_ASKS_YES} AND {{row}}.result != '' THEN {{row}}.result ELSE {{row}}.needs END"
)
_CAME_BACK = "('reported', 'input_required', 'blocked', 'failed', 'canceled')"

MIGRATION = Migration(
    "agent_session_lines_001",
    f"""
CREATE TABLE session_lines (
  id INTEGER PRIMARY KEY AUTOINCREMENT, chat TEXT NOT NULL,
  work TEXT NOT NULL CHECK (work IN ('task', 'agent')), ref INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('started', 'told', 'said', 'asked', 'finished', 'failed', 'stopped')),
  agent TEXT, session TEXT, title TEXT NOT NULL, text TEXT NOT NULL DEFAULT '', time TEXT NOT NULL,
  turn INTEGER, place TEXT NOT NULL DEFAULT 'end', answered INTEGER NOT NULL DEFAULT 0);
CREATE INDEX session_lines_chat ON session_lines (chat, id);
CREATE INDEX session_lines_work ON session_lines (work, ref);
CREATE TABLE session_files (session TEXT NOT NULL, path TEXT NOT NULL, time TEXT NOT NULL, PRIMARY KEY (session, path));

INSERT INTO session_files (session, path, time)
  SELECT session, undo_path, MIN(time) FROM activity WHERE undo_path IS NOT NULL AND undo_existed = 0
  AND undone = 0 AND session IN (SELECT id FROM agent_sessions) GROUP BY session, undo_path;

INSERT INTO session_lines {_COLUMNS}
  SELECT t.assigner_session, 'agent', t.id, 'started', t.owner, t.owner_session, t.objective, '', t.created,
    t.assigner_turn, COALESCE(t.tool_call, 'end') FROM team_tasks t WHERE t.assigner_session IS NOT NULL;
INSERT INTO session_lines {_COLUMNS}
  SELECT r.session, 'agent', t.id, CASE WHEN r.text LIKE '% asked about task %' THEN 'asked'
      WHEN r.text LIKE '% reported task %' THEN 'finished' ELSE 'failed' END,
    t.owner, t.owner_session, t.objective, COALESCE(CASE WHEN r.text LIKE '% asked about task %' THEN
      (SELECT c.text FROM agent_channel c WHERE c.task = t.id AND c.kind = 'ask' AND c.time <= r.created ORDER BY c.id DESC LIMIT 1)
      WHEN r.text LIKE '% reported task %' THEN t.outcome ELSE t.failure END, ''),
    COALESCE(r.created, t.updated), r.id, 'start'
  FROM agent_turns r JOIN team_tasks t ON t.id = CAST(substr(r.cause, 6) AS INTEGER)
  WHERE r.origin = 'task-report' AND r.cause LIKE 'task:%' ORDER BY r.id;
INSERT INTO session_lines {_COLUMNS}
  SELECT t.assigner_session, 'agent', t.id, CASE WHEN t.outcome IS NOT NULL THEN 'finished' ELSE 'failed' END,
    t.owner, t.owner_session, t.objective, COALESCE(t.outcome, t.failure, ''), t.updated,
    CASE WHEN t.wake = 'assigner' THEN NULL ELSE t.assigner_turn END, COALESCE(t.tool_call, 'end')
  FROM team_tasks t WHERE t.assigner_session IS NOT NULL
    AND t.state IN ('reported', 'verified', 'rejected', 'blocked', 'failed')
    AND NOT EXISTS (SELECT 1 FROM session_lines l WHERE l.work = 'agent' AND l.ref = t.id AND l.kind != 'started');
UPDATE session_lines SET answered = 1 WHERE work = 'agent' AND kind = 'asked'
  AND ref NOT IN (SELECT id FROM team_tasks WHERE state = 'input_required');

INSERT INTO session_lines {_COLUMNS}
  SELECT set_up_in, 'task', id, 'started', 'session', chat, title, '', started,
    COALESCE((SELECT p.turn FROM agent_parts p JOIN agent_turns r ON r.id = p.turn WHERE r.session = tasks.set_up_in
      AND p.part LIKE '%[task:' || tasks.id || ']%' AND json_extract(p.part, '$.type') = 'tool-output-available' ORDER BY p.id LIMIT 1),
      (SELECT MAX(r.id) FROM agent_turns r WHERE r.session = tasks.set_up_in AND r.created <= tasks.started)), 'end'
  FROM tasks WHERE started IS NOT NULL AND set_up_in IS NOT NULL AND chat IS NOT set_up_in;
INSERT INTO session_lines (chat, work, ref, kind, agent, session, title, text, time, turn, place, answered)
  SELECT t.set_up_in, 'task', t.id, 'asked', 'session', t.chat, t.title, s.text, s.at,
    (SELECT MAX(r.id) FROM agent_turns r WHERE r.session = t.set_up_in AND r.created <= s.at), 'end', 1
  FROM task_steps s JOIN tasks t ON t.id = s.task WHERE t.started IS NOT NULL AND t.set_up_in IS NOT NULL
    AND t.chat IS NOT t.set_up_in AND s.state = 'done' AND s.at IS NOT NULL AND json_extract(s.waits_for, '$.on') = 'you'
  ORDER BY s.at;
INSERT INTO session_lines {_COLUMNS}
  SELECT set_up_in, 'task', id, {_TASK_ASKS.format(row="tasks")}, 'session', chat, title, {_TASK_ASKS_TEXT.format(row="tasks")},
    COALESCE(updated, started), {_turn("tasks.set_up_in")}, 'end' FROM tasks
  WHERE started IS NOT NULL AND set_up_in IS NOT NULL AND chat IS NOT set_up_in AND needs != ''
    AND done_by = 'posty' AND status NOT IN ('done', 'stopped');
INSERT INTO session_lines {_COLUMNS}
  SELECT set_up_in, 'task', id, 'finished', 'session', chat, title, result, completed,
    (SELECT MAX(r.id) FROM agent_turns r WHERE r.session = tasks.set_up_in AND r.created <= tasks.completed), 'end'
  FROM tasks WHERE started IS NOT NULL AND set_up_in IS NOT NULL AND chat IS NOT set_up_in AND status = 'done'
    AND completed IS NOT NULL AND done_by = 'posty' ORDER BY completed;

CREATE TRIGGER session_line_agent_started AFTER INSERT ON team_tasks WHEN NEW.assigner_session IS NOT NULL BEGIN
  INSERT INTO session_lines {_COLUMNS} VALUES (NEW.assigner_session, 'agent', NEW.id, 'started', NEW.owner,
    NEW.owner_session, NEW.objective, '', NEW.created, NEW.assigner_turn, COALESCE(NEW.tool_call, 'end'));
END;
CREATE TRIGGER session_line_agent_back AFTER UPDATE OF state, wake, assigner_session ON team_tasks
WHEN NEW.wake = 'assigner' AND NEW.assigner_session IS NOT NULL AND NEW.state IN {_CAME_BACK}
  AND (OLD.wake IS NOT 'assigner' OR OLD.state IS NOT NEW.state OR OLD.assigner_session IS NOT NEW.assigner_session) BEGIN
  DELETE FROM session_lines WHERE work = 'agent' AND ref = NEW.id AND turn IS NULL;
  INSERT INTO session_lines {_COLUMNS} VALUES (NEW.assigner_session, 'agent', NEW.id, {_AGENT_KIND.format(state="NEW.state")},
    NEW.owner, NEW.owner_session, NEW.objective, {_AGENT_TEXT.format(row="NEW")}, {_NOW}, NULL, 'end');
END;
CREATE TRIGGER session_line_agent_heard AFTER UPDATE OF wake ON team_tasks
WHEN OLD.wake = 'assigner' AND NEW.wake IS NOT 'assigner' BEGIN
  UPDATE session_lines SET turn = {_turn("session_lines.chat")}, place = {_place("session_lines.chat", START)}
    WHERE work = 'agent' AND ref = NEW.id AND turn IS NULL;
END;
CREATE TRIGGER session_line_agent_answered AFTER UPDATE OF state ON team_tasks
WHEN OLD.state = 'input_required' AND NEW.state != 'input_required' BEGIN
  UPDATE session_lines SET answered = 1 WHERE work = 'agent' AND ref = NEW.id AND kind = 'asked';
END;
CREATE TRIGGER session_line_message AFTER INSERT ON agent_channel
WHEN NEW.task IS NOT NULL AND NEW.run IS NOT NULL AND NEW.kind IN ('answer', 'note', 'reject') BEGIN
  INSERT INTO session_lines {_COLUMNS}
    SELECT t.assigner_session, 'agent', t.id, CASE WHEN r.session = t.assigner_session THEN 'told' ELSE 'said' END,
      t.owner, t.owner_session, t.objective, NEW.text, NEW.time, {_turn("t.assigner_session")}, {_place("t.assigner_session", END)}
    FROM team_tasks t JOIN agent_turns r ON r.id = NEW.run WHERE t.id = NEW.task AND t.assigner_session IS NOT NULL;
END;

CREATE TRIGGER session_line_task_started AFTER UPDATE OF started ON tasks
WHEN NEW.started IS NOT NULL AND OLD.started IS NULL AND NEW.set_up_in IS NOT NULL AND NEW.chat IS NOT NEW.set_up_in BEGIN
  INSERT INTO session_lines {_COLUMNS} VALUES (NEW.set_up_in, 'task', NEW.id, 'started', 'session', NEW.chat, NEW.title, '',
    NEW.started, {_turn("NEW.set_up_in")}, 'end');
END;
CREATE TRIGGER session_line_task_asked AFTER UPDATE OF needs ON tasks
WHEN NEW.needs IS NOT OLD.needs AND NEW.started IS NOT NULL AND NEW.set_up_in IS NOT NULL AND NEW.chat IS NOT NEW.set_up_in BEGIN
  UPDATE session_lines SET answered = 1 WHERE work = 'task' AND ref = NEW.id AND kind IN ('asked', 'failed');
  INSERT INTO session_lines {_COLUMNS}
    SELECT NEW.set_up_in, 'task', NEW.id, {_TASK_ASKS.format(row="NEW")}, 'session', NEW.chat, NEW.title,
      {_TASK_ASKS_TEXT.format(row="NEW")}, {_NOW}, {_turn("NEW.set_up_in")}, 'end' WHERE NEW.needs != '';
END;
CREATE TRIGGER session_line_task_done AFTER UPDATE OF status ON tasks
WHEN NEW.status = 'done' AND OLD.status != 'done' AND NEW.started IS NOT NULL AND NEW.set_up_in IS NOT NULL
  AND NEW.chat IS NOT NEW.set_up_in AND NEW.done_by = 'posty' BEGIN
  UPDATE session_lines SET answered = 1 WHERE work = 'task' AND ref = NEW.id AND kind IN ('asked', 'failed');
  INSERT INTO session_lines {_COLUMNS} VALUES (NEW.set_up_in, 'task', NEW.id, 'finished', 'session', NEW.chat, NEW.title,
    NEW.result, {_NOW}, {_turn("NEW.set_up_in")}, 'end');
END;
""",
)

# A question with choices keeps which it was, so it's answered where it came back too, and says what
# was answered.
_QUESTION = (
    "(SELECT q.id FROM channel_messages q WHERE q.session = {row}.{chat} AND q.kind = 'ask'"
    " AND substr(q.text, 1, 300) = {row}.{text} ORDER BY q.id DESC LIMIT 1)"
)
QUESTIONS_MIGRATION = Migration(
    "agent_session_lines_002",
    f"""
ALTER TABLE session_lines ADD COLUMN question INTEGER;
UPDATE session_lines SET question = {_QUESTION.format(row="session_lines", chat="session", text="text")}
  WHERE work = 'task' AND kind = 'asked';
CREATE TRIGGER session_line_question AFTER INSERT ON session_lines WHEN NEW.work = 'task' AND NEW.kind = 'asked' BEGIN
  UPDATE session_lines SET question = {_QUESTION.format(row="NEW", chat="session", text="text")} WHERE id = NEW.id;
END;
""",
)

# A task can be taken up again in another chat: what comes back goes to every chat that asked.
_ASKING = (
    "(SELECT DISTINCT chat FROM session_lines WHERE work = 'task' AND ref = NEW.id"
    " AND kind = 'started') a"
)
ASKING_MIGRATION = Migration(
    "agent_session_lines_003",
    f"""
DROP TRIGGER session_line_task_asked;
DROP TRIGGER session_line_task_done;
CREATE TRIGGER session_line_task_asked AFTER UPDATE OF needs ON tasks
WHEN NEW.needs IS NOT OLD.needs AND NEW.started IS NOT NULL BEGIN
  UPDATE session_lines SET answered = 1 WHERE work = 'task' AND ref = NEW.id AND kind IN ('asked', 'failed');
  INSERT INTO session_lines {_COLUMNS}
    SELECT a.chat, 'task', NEW.id, {_TASK_ASKS.format(row="NEW")}, 'session', NEW.chat, NEW.title,
      {_TASK_ASKS_TEXT.format(row="NEW")}, {_NOW}, {_turn("a.chat")}, 'end' FROM {_ASKING} WHERE NEW.needs != '';
END;
CREATE TRIGGER session_line_task_done AFTER UPDATE OF status ON tasks
WHEN NEW.status = 'done' AND OLD.status != 'done' AND NEW.started IS NOT NULL AND NEW.done_by = 'posty' BEGIN
  UPDATE session_lines SET answered = 1 WHERE work = 'task' AND ref = NEW.id AND kind IN ('asked', 'failed');
  INSERT INTO session_lines {_COLUMNS}
    SELECT a.chat, 'task', NEW.id, 'finished', 'session', NEW.chat, NEW.title, NEW.result, {_NOW}, {_turn("a.chat")}, 'end'
    FROM {_ASKING};
END;
""",
)

# Closed by mistake and opened again, a task isn't finished, so its chat doesn't say so. One that
# came back with a report did finish once, and keeps its line.
REOPENED_MIGRATION = Migration(
    "agent_session_lines_004",
    """
DELETE FROM session_lines WHERE work = 'task' AND kind = 'finished' AND COALESCE(text, '') = ''
  AND ref IN (SELECT id FROM tasks WHERE status != 'done');
CREATE TRIGGER session_line_task_reopened AFTER UPDATE OF status ON tasks
WHEN OLD.status = 'done' AND NEW.status != 'done' BEGIN
  DELETE FROM session_lines WHERE work = 'task' AND ref = NEW.id AND kind = 'finished' AND COALESCE(text, '') = '';
END;
""",
)


def taken_up(ctx: Context, chat: str, task: int) -> None:
    """A task that's going on, asked about in another chat: it shows there from now on, once."""
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            f"INSERT INTO session_lines {_COLUMNS} SELECT ?, 'task', id, 'started', 'session',"  # noqa: S608
            f" chat, title, '', {_NOW}, {_turn('?')}, 'end' FROM tasks WHERE id = ? AND NOT EXISTS"
            " (SELECT 1 FROM session_lines WHERE chat = ? AND work = 'task' AND ref = tasks.id"
            " AND kind = 'started')",
            (chat, chat, task, chat),
        )


def lines(ctx: Context, chat: str) -> SessionLines:
    """What this chat shows, in the order it happened, each at a turn that's on the screen."""
    from nexusai.modules.agent import citations, module, team

    db = ctx.bus.db
    stalled = module.model_waits()
    rows = db.fetch_all(
        "SELECT l.*, COALESCE(w.owner_session, t.chat, l.session) AS now_in, w.state,"
        " COALESCE(t.title, NULLIF(w.title, ''), l.title) AS called, c.status AS doing, q.answer,"
        " COALESCE(NULLIF(q.text, ''), l.text) AS words"
        " FROM session_lines l LEFT JOIN team_tasks w ON l.work = 'agent' AND w.id = l.ref"
        " LEFT JOIN tasks t ON l.work = 'task' AND t.id = l.ref"
        " LEFT JOIN agent_sessions c ON c.id = COALESCE(w.owner_session, t.chat, l.session)"
        " LEFT JOIN channel_messages q ON q.id = l.question"
        " WHERE l.chat = ? ORDER BY l.id",
        (chat,),
    )
    turns = db.fetch_all(
        "SELECT id, COALESCE(retry_of, id) AS root, chosen FROM agent_turns WHERE session = ?"
        " ORDER BY id",
        (chat,),
    )
    shown = {int(row["root"]): int(row["id"]) for row in turns if row["chosen"]}
    root = {int(row["id"]): int(row["root"]) for row in turns}
    found = []
    for row in rows:
        turn, place = row["turn"], row["place"]
        if turn is not None and turn not in shown.values():
            # Its answer was tried again, or edited away. What was done inside it stays with that
            # version; what the person is still owed stands with the one on the screen.
            instead = shown.get(root.get(turn, turn))
            if row["work"] == "agent" and (instead is None or place != START):
                continue
            if instead is None:
                turn = max((one for one in shown.values() if one < turn), default=None)
            else:
                turn = instead
            place = place if place == START else END
        text = team.FAILURES.get(row["words"], row["words"])
        if row["kind"] == "started" and row["work"] == "agent":
            # What it was asked, which its line was saved with as its title.
            text = row["title"]
        cited = citations.Citations(ctx, session=row["now_in"] or "")
        text = cited.rewrite(text)
        found.append(
            SessionLine(
                id=row["id"],
                kind=row["kind"],
                work=row["work"],
                ref=row["ref"],
                agent=row["agent"],
                session=row["now_in"] if row["doing"] is not None else None,
                title=row["called"].strip(),
                text=text,
                time=row["time"],
                turn=turn,
                place=place,
                answered=bool(row["answered"]),
                state=row["state"],
                waiting=row["doing"] == "waiting",
                held=stalled if row["doing"] not in {"running", "queued", "waiting"} else None,
                question=row["question"],
                answer=row["answer"],
                sources=cited.cited(),
            )
        )
    return SessionLines(lines=found)


def forget(tx: Any, chats: list[str]) -> None:
    """With their chat. A line about one of them in another chat stays, leading nowhere."""
    marks = ",".join("?" * len(chats))
    tx.execute(f"DELETE FROM session_lines WHERE chat IN ({marks})", chats)  # noqa: S608
    tx.execute(f"UPDATE session_lines SET session = NULL WHERE session IN ({marks})", chats)  # noqa: S608
    tx.execute(f"DELETE FROM session_files WHERE session IN ({marks})", chats)  # noqa: S608


def made(ctx: Context, session: str, paths: list[Path]) -> None:
    """Files a session wrote, kept so they can hang under it."""
    with ctx.bus.db.transaction() as tx:
        for path in paths:
            tx.execute(
                f"INSERT OR IGNORE INTO session_files (session, path, time) VALUES (?, ?, {_NOW})",  # noqa: S608
                (session, str(path)),
            )


def moved(ctx: Context, origin: Path, target: Path) -> None:
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "UPDATE OR REPLACE session_files SET path = ? WHERE path = ?",
            (str(target), str(origin)),
        )


def files(ctx: Context) -> FilesMade:
    """What sessions made that's still there and that the person can open."""
    from nexusai.modules.agent import sources

    home = ctx.config.home.resolve()
    found = []
    for row in ctx.bus.db.fetch_all("SELECT session, path FROM session_files ORDER BY time, path"):
        path = Path(row["path"])
        if path.is_file() and sources.link(ctx, path):
            found.append(
                FileMade(
                    session=row["session"],
                    name=path.name,
                    path=path.resolve().relative_to(home).as_posix(),
                )
            )
    return FilesMade(files=found)

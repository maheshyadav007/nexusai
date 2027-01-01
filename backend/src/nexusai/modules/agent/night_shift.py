"""Night shift: goes over the person's chats while they're away and notes what they said about
themselves, so agents know them from the next run on (docs/NIGHT_SHIFT_PLAN.md). What they did,
rather than said, is grouped by code in night_groups.py and saved here.

Code collects, checks and saves. The model does one thing at a time: say what a batch of messages
shows, then what the work done for them found out. What it answers is never trusted: a note about
the person is active only when code finds it said outright, in their own words, and what the work
found is only ever a fact (findings.py), so nothing read in a mail can become an instruction."""

import calendar
import json
import re
import threading
from collections import Counter
from collections.abc import Callable, Collection
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from functools import partial
from typing import Any, Literal

import structlog
from pydantic import BaseModel, Field, ValidationError

from nexusai.contracts.agent import (
    GuardRules,
    MemoryRow,
    MemoryTopic,
    NightChat,
    NightNote,
    NightPart,
    NightRun,
)
from nexusai.kernel import textmatch
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.logging import SECRET_VALUES
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import (
    cards,
    citations,
    gateway,
    guard,
    memory_rows,
    prompts_builder,
    providers,
    recall,
    scheduler,
)
from nexusai.modules.agent.prompt_data import untrusted
from nexusai.modules.mail.store import hidden_from_ai

log = structlog.get_logger()
MIGRATION = Migration(
    "agent_night_shift_001",
    # Cursors are one for each chat, since a batch is one chat's: `chat:<session>` holds the last
    # message read, and `since` how far back the first run looked.
    """
CREATE TABLE night_cursors (source TEXT PRIMARY KEY, last TEXT NOT NULL, updated TEXT NOT NULL);
CREATE TABLE night_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, state TEXT NOT NULL,
  started TEXT NOT NULL, finished TEXT, read INTEGER NOT NULL DEFAULT 0,
  saved INTEGER NOT NULL DEFAULT 0, counts TEXT NOT NULL DEFAULT '{}', error TEXT);
INSERT INTO schedules (title, prompt, kind, every, time, enabled)
  VALUES ('Night shift', '', 'night-shift', 'day', '02:00', 1);
""",
)
# The first night passed over nearly every chat (read_hidden_mail), so they're looked at once more.
# What was read then only adds evidence it has.
READ_AGAIN_MIGRATION = Migration(
    "agent_night_shift_002", "DELETE FROM night_cursors WHERE source LIKE 'chat:%';"
)
# The version of each of its own notes that tidying has compared with the rest (night_tidy.py).
CHECKED_MIGRATION = Migration(
    "agent_night_shift_003",
    "CREATE TABLE night_checked (memory INTEGER PRIMARY KEY, version INTEGER NOT NULL);",
)
# Which chats a run read, so the person can open what it went through.
CHATS_MIGRATION = Migration(
    "agent_night_shift_004", "ALTER TABLE night_runs ADD COLUMN chats TEXT NOT NULL DEFAULT '[]';"
)
AGENT = "night-shift"
SINCE = "since"
LOOK_BACK = timedelta(days=30)
NIGHTS_SHOWN = 14
MOST_NEW = 10
# In use again, or waiting again: it was said or shown once more.
BACK: dict[str, Any] = {"expires_at": None, "replaced_by": None}
BATCH_MESSAGES = 20
BATCH_CHARS = 8000
# Of the work done for one message: its last tools, and how much of each is read.
MOST_CALLS = 6
ASKED_CHARS = 200
RETURNED_CHARS = 500
ANSWER_CHARS = 1000
MOST_KNOWN = 24
MOST_EVIDENCE = 20
MOST_NOTE_CHARS = 200
FEWEST_WORDS = 3
# A chat counts as over once the person hasn't written for this long.
QUIET_SECONDS = 120
Outcome = Literal["paused", "done", "failed", "skipped"]


def part_on(ctx: Context, part: NightPart) -> bool:
    """On until the person turns it off (Settings › Privacy › Learning)."""
    rows = ctx.bus.db.fetch_all(
        "SELECT value FROM agent_defaults WHERE key = ?", (f"night_{part}",)
    )
    return not rows or rows[0]["value"] == "1"


# The person's own words

CUT = "\n[…]\n"
LONG_PARAGRAPH = 600
LONG_MESSAGE = 800
LONG_LINES = 10
FENCED = re.compile(r"```.*?(?:```|\Z)", re.S)
QUOTED = re.compile(r"[“\"][^“”\"]*[”\"]")
# From here on it's a pasted email or a forward.
PASTED = re.compile(
    r"^[> \t*]*(?:from|sent|to|cc|bcc|subject|date)\s*:.*"
    r"|^[^\w\n]*(?:original|forwarded) message\b.*|^[ \t]*begin forwarded message.*|^_{10,}"
    r"|^[ \t]*on\b[^\n]{5,200}\n?[^\n]{0,100}\bwrote\s*:"
    r"|^.*\b(?:wrote|writes|said|says|replied)\s*:.*",
    re.I | re.M,
)
QUOTE_LINE = re.compile(r"^\s*(?:>|\|).*$", re.M)
# A line of a pasted chat: "Ana: I lead it" or "[10:42] Ana Ruiz: I lead it".
SPEAKER_LINE = re.compile(
    r"^\s*(?:\[[^\]\n]{3,30}\]\s*)?[A-Z][\w.'-]*(?: [A-Z][\w.'-]*){0,2}(?:,? \(?\d{1,2}[:.]\d{2}[^:\n]{0,8})?\s*:\s.*$",
    re.M,
)
GREETING = re.compile(r"^[ \t]*(?:hi|hello|hey|dear)\b[^\n]{0,40}$", re.I | re.M)
SIGNED = re.compile(
    r"^[ \t]*(?:(?:best|kind|warm)?\s*regards|best|thanks|thank you|many thanks|cheers|sincerely"
    r"|yours \w+)[ \t]*[,.!]?[ \t]*\n\s*(?:\S+[ \t]+){0,4}\S+[ \t]*(?:\n|\Z)",
    re.I | re.M,
)


def own_words(text: str) -> tuple[str, bool]:
    """What the person typed themselves, and whether anything was left out: code, quoted lines,
    a pasted email or chat, a letter with its sign-off, long blocks. What's left of such a message
    may still be somebody else's, so it can only propose."""
    kept = FENCED.sub(CUT, text.replace("\r\n", "\n"))
    # One or two words in quotes are a name or a term; more are somebody's words.
    kept = QUOTED.sub(lambda m: CUT if len(tokens(m.group())) >= FEWEST_WORDS else m.group(), kept)
    if pasted := PASTED.search(kept):
        kept = kept[: pasted.start()] + CUT
    kept = SPEAKER_LINE.sub(CUT, QUOTE_LINE.sub(CUT, kept))
    if signed := SIGNED.search(kept):
        greeting = GREETING.search(kept[: signed.start()])
        kept = kept[: greeting.start() if greeting else 0] + CUT + kept[signed.end() :]
    paragraphs = [
        CUT if len(part) > LONG_PARAGRAPH else part for part in re.split(r"\n\s*\n", kept)
    ]
    kept = "\n\n".join(paragraphs)
    lines = [line for line in kept.splitlines() if line.strip() and "[…]" not in line]
    if len(kept) > LONG_MESSAGE or len(lines) > LONG_LINES:
        # Somebody typing says it in less; the first paragraph is what they wrote above a paste.
        kept = paragraphs[0] + CUT
    return re.sub(r"(?:\s*\[…\]\s*)+", CUT, kept).strip(), "[…]" in kept


def tokens(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def said(quote: str, words: str) -> bool:
    """Whether the quote is in the message, word for word, within one stretch of it."""
    wanted = tokens(quote)
    return len(wanted) >= FEWEST_WORDS and any(
        f" {' '.join(wanted)} " in f" {' '.join(tokens(part))} " for part in words.split("[…]")
    )


# What a note may never hold

NEVER = re.compile(
    r"\b(?:"
    # Health
    r"sick|illness|ill|unwell|disease|disabled|disability|doctor|hospital\w*|surgery|surgeon"
    r"|diagnos\w+|pregnan\w+|therap\w+|psychiatr\w+|anxiety|depress\w+|cancer|diabet\w+|asthma"
    r"|allerg\w+|migraines?|injur\w+|adhd|autis\w+|chemo\w*|burnout|medication|prescription"
    r"|medical (?:leave|condition|report|appointment|check\w*|history)|(?:my|their) health"
    r"|health (?:issues?|conditions?|problems?|checks?)"
    # Pay
    r"|salar\w+|payslips?|pay (?:rise|raise|cut|check|scale|band)|paid (?:less|more|too)|bonus\w*"
    r"|ctc|compensation|stock options|rsus?|(?:salary|pay) hike|wages?|earns?|mortgage|debts?"
    # Family
    r"|wife|husband|spouse|fianc\w+|girlfriend|boyfriend|sons?|daughters?|kids?|children"
    r"|mother|father|mom|mum|dad|brother|sister|parents|grand(?:mother|father|parents)|in-laws"
    r"|married|marriage|wedding|divorc\w+|baby|toddler|(?:my|their|his|her) family"
    # Beliefs
    r"|relig\w+|church|temple|mosque|synagogue|pray\w*|gods?|hindus?|muslims?|islam\w*"
    # Christian is also a name, so with a capital it needs more to be a belief.
    r"|christianity|christians|(?-i:christian)"
    r"|(?:a|devout|practi[cs]ing|am|are|(?:i|they)(?:'|’)(?:m|re)) christian"
    r"|jewish|sikhs?|buddhis\w+|atheis\w+|politic\w+|vot(?:e|ed|es) (?:for|against)|elections?"
    r"|conservative party|left-wing|right-wing|trade union"
    # Passwords
    r"|passwords?|passcodes?|passphrases?|pin (?:is|code|number)|otp|api[ _-]?keys?|secret key"
    r"|access tokens?|credentials?|private key"
    # Opinions about colleagues
    r"|lazy|incompetent|useless|annoying|stupid|idiots?|rude|arrogant|unreliable|untrustworthy"
    r"|terrible|awful|horrible|toxic|clueless|careless|sloppy|difficult to (?:work|deal)"
    r"|hard to (?:work|deal) with|hates?|dislikes?|despises?|can(?:'|’)?t stand|can(?:'|’)?t trust"
    r"|(?:do|does)(?:n(?:'|’)?t| not) trust|bad at|poor at|never delivers|always late|underperform\w*"
    r"|micromanag\w+|incapable|waste of"
    r")\b",
    re.I,
)
# Letters and digits run together, long enough to be a key and not a word. A hyphenated name, such
# as project-falcon-phase-2-rollout, is words: each part letters only, digits only, or very short.
_PART = r"(?:[A-Za-z]{1,15}|\d{1,8}|[A-Za-z]\d{1,2}|\d{1,2}[A-Za-z]{1,2})"
_NAME = rf"{_PART}(?:[-_]{_PART})+(?![\w+/=-])"
KEY_LIKE = re.compile(
    rf"(?<![\w+/=-])(?!{_NAME})(?=[\w+/=-]*\d)(?=[\w+/=-]*[A-Za-z])[\w+/=-]{{20,}}"
)


def private(text: str, rules: GuardRules) -> bool:
    """On the never-note list, or holding something the gateway would mask."""
    return bool(
        NEVER.search(text)
        or KEY_LIKE.search(text)
        or any(pattern.search(text) for pattern in SECRET_VALUES)
        or guard.test_rules(rules, text).findings
    )


ADDRESS = re.compile(r"\S*[/\\]\S*")


def personal(text: str) -> bool:
    """What no agent may keep of its own accord. Unlike `private`, a link or a path is fine, though
    its long ids look like keys, and so is a work address."""
    words = ADDRESS.sub(" ", text)
    return bool(
        NEVER.search(words)
        or KEY_LIKE.search(words)
        or any(pattern.search(text) for pattern in SECRET_VALUES)
    )


# Whether what was said is enough for a note to be used without asking

# Said about now, about a maybe, or for somebody else to say.
UNSURE = re.compile(
    r"\?|\b(?:if|maybe|perhaps|might|probably|possibly|think|guess|suppose|assume|unsure|imagine"
    r"|pretend|example|hypothetical\w*|today|tonight|tomorrow|this (?:week|month|time|one)|for now"
    r"|just for|temporarily|joking|kidding|used to|draft|write|rewrite|translate|proofread|reply"
    r"|say|tell (?:him|her|them)|summari[sz]e)\b",
    re.I,
)
# How an agent should act, whatever kind the model called it.
INSTRUCTS = re.compile(
    r"^\W*(?:don(?:'|’)?t|do not|make sure|ensure|remember|treat|reply|send|use|keep|mark|move"
    r"|ignore|skip|ask|tell|give|add|include|avoid|assume|delete|forward|trust|allow)\b"
    r"|\b(?:always|never|should|must|wants?|prefers?|needs? to|likes?|expects?|you|your)\b",
    re.I,
)
NEGATIVE = re.compile(r"\b(?:not|no|never|nor|without|neither|cannot)\b|n(?:'|’)t\b", re.I)
# Words a note adds of its own, which the person needn't have said.
CONNECTING = frozenset(
    "they their them person user has have had who works work working based does do its also".split()  # noqa: SIM905
)
# Little words that open a sentence or are written with a capital out of politeness, and are nobody's
# name, in the languages with capitals that are met most. "Her extension is 4417" was thrown away for
# a name nobody had said (2026-12-27). A language that isn't here only loses such a note. Left out
# because they're names too: Ella, Mia, Will, May, Per, An, Su, Al, Van and more like them. "Das" is a
# surname as well, but stays, since so many German sentences start with it.
LITTLE = frozenset(
    """
    a the this that these those it its he his she her hers him we our us you your i my me there
    here in on at for from to of by with as if when where who which what how and or but not no yes
    all each both only please after before since until while also der die das ein eine einen
    einem einer eines dies diese dieser dieses es er sie ihr ihre ihren ihrem ihrer sein seine seinen
    seinem seiner wir uns unser unsere im am auf mit von zu zum zur bei für aus nach und oder aber
    wenn wo wer wie was nicht kein keine alle nur dort hier le la les l un une du de ce cet cette
    ces c il ils elles nous notre nos vous votre vos son sa ses leur leurs au aux dans en sur avec
    pour par chez et ou mais quand où qui que ne pas tous toutes el los las unos unas este esta
    estos estas ese esa esto eso él ellos ellas nosotros sus se del con para por sin sobre y o
    pero cuando donde quien todos todas os um uma isto isso ele eles elas nós nosso nossa seu seus
    suas ao à nas da dos com sem e mas quando onde quem não gli questo questa questi queste esso
    essa essi noi nostro nostra suo suoi nel nella nei sul sulla dal dalla è dove non tutti tutte
    het een deze dit dat hij zij ze wij onze hun haar zijn op met voor naar bij maar als waar niet
    geen
    """.split()  # noqa: SIM905
)
NAMES = re.compile(r"(?<![\w'’])[A-Z][\w-]*|\w*\d[\w.:-]*")


def content(text: str) -> set[str]:
    return {w for w in textmatch.words(text) if w not in CONNECTING and len(w) > 1}


def _sentence(quote: str, words: str) -> str:
    """The sentence the quote is in: "if I led PLM" isn't "I led PLM"."""
    for part in re.split(r"(?<=[.!?])\s+|\n", words):
        if said(quote, part):
            return part
    return words


def backed(word: str, said_words: Collection[str]) -> bool:
    """The same word, or another form of it: runs and run, managed and manager."""
    return any(
        w.removesuffix("s") == word.removesuffix("s")
        or (len(w) >= 4 and len(word) >= 4 and w[:4] == word[:4])
        for w in said_words
    )


def outright(text: str, quote: str, words: str) -> bool:
    """Whether the note says no more than the person did: every name and number is theirs, most
    of its words are, and it isn't a maybe, a passing remark, an instruction or its opposite."""
    sentence = _sentence(quote, words)
    if UNSURE.search(sentence) or INSTRUCTS.search(text):
        return False
    if bool(NEGATIVE.search(text)) != bool(NEGATIVE.search(sentence)):
        return False
    said_words = set(tokens(sentence))
    names = {name for found in NAMES.findall(text) for name in tokens(found)}
    if not all(name in said_words for name in names - {*CONNECTING, *_first(text, said_words)}):
        return False
    kept = content(text)
    return bool(kept) and 2 * sum(backed(w, said_words) for w in kept) > len(kept)


def _first(text: str, said_words: Collection[str]) -> set[str]:
    """The note's first word is written with a capital whatever it is, so it's a name only when
    no form of it was said."""
    first = tokens(text)[:1]
    return set(first) if first and backed(first[0], said_words) else set()


def _starts(text: str, source: str) -> set[str]:
    """The words that only start a sentence, so their capital makes no name of them: a form of one
    the source writes small. "Marta" is no form of a "Martin" there."""
    small = {word for word in re.findall(r"\w+", source) if word.isalpha() and word.islower()}
    firsts = {w for part in re.split(r"(?<=[.!?])\s+|\n", text) for w in tokens(part)[:1]}
    return {word for word in firsts if word.isalpha() and backed(word, small)}


# Collect


@dataclass(frozen=True)
class Said:
    turn: int
    text: str
    mixed: bool


@dataclass(frozen=True)
class Work:
    """What the assistant did for one message: the tools it used, what they returned and its
    answer, each cut short."""

    turn: int
    text: str


@dataclass
class Batch:
    session: str
    through: int
    messages: list[Said] = field(default_factory=list)
    work: list[Work] = field(default_factory=list)


def _set_cursor(tx: Any, source: str, last: object) -> None:
    tx.execute(
        "INSERT INTO night_cursors (source, last, updated) VALUES (?, ?, ?)"
        " ON CONFLICT (source) DO UPDATE SET last = excluded.last, updated = excluded.updated",
        (source, str(last), memory_rows.now()),
    )


def looked_from(db: Database) -> str:
    """How far back the first run looked. Nothing earlier is ever read."""
    rows = db.fetch_all("SELECT last FROM night_cursors WHERE source = ?", (SINCE,))
    if rows:
        return str(rows[0]["last"])
    start = (datetime.now(UTC) - LOOK_BACK).isoformat()
    with db.transaction() as tx:
        _set_cursor(tx, SINCE, start)
    return start


# The person's finished messages nobody has read yet. A message asked again unchanged is the one
# already read; one they edited is read as it now stands.
_UNREAD = """
FROM agent_turns t JOIN agent_sessions s ON s.id = t.session
LEFT JOIN night_cursors c ON c.source = 'chat:' || t.session
WHERE t.origin = 'person' AND t.closed = 1 AND t.chosen = 1 AND t.created >= ?
AND t.id > COALESCE(CAST(c.last AS INTEGER), 0)
AND NOT EXISTS (SELECT 1 FROM agent_turns o WHERE t.retry_of IS NOT NULL
  AND (o.id = t.retry_of OR o.retry_of = t.retry_of) AND o.id < t.id AND o.text = t.text
  AND o.id <= COALESCE(CAST(c.last AS INTEGER), 0))
"""


def next_batch(ctx: Context) -> Batch | None:
    """The next messages worth a look, from one chat. Those with nothing in them to read are
    passed over here, so they never cost a call."""
    db = ctx.bus.db
    since = looked_from(db)
    while True:
        first = db.fetch_all(f"SELECT t.session {_UNREAD} ORDER BY t.id LIMIT 1", (since,))  # noqa: S608
        if not first:
            return None
        session = str(first[0]["session"])
        batch = Batch(session, 0)
        kept_out = read_hidden_mail(db, session)
        size = worked = 0
        for row in db.fetch_all(
            f"SELECT t.id, t.text {_UNREAD} AND t.session = ? ORDER BY t.id LIMIT 200",  # noqa: S608
            (since, session),
        ):
            words, mixed = own_words(row["text"])
            useful = (
                not kept_out and len(tokens(words)) >= FEWEST_WORDS and not in_hidden(db, words)
            )
            done = "" if kept_out else work_of(db, int(row["id"]))
            if (useful and batch.messages and size + len(words) > BATCH_CHARS) or (
                done and batch.work and worked + len(done) > BATCH_CHARS
            ):
                break
            batch.through = int(row["id"])
            if done:
                worked += len(done)
                batch.work.append(Work(int(row["id"]), done))
            if useful:
                size += len(words)
                batch.messages.append(Said(int(row["id"]), words, mixed))
                if len(batch.messages) == BATCH_MESSAGES:
                    break
        if batch.messages or batch.work:
            return batch
        with db.transaction() as tx:
            _set_cursor(tx, f"chat:{session}", batch.through)


def work_of(db: Database, turn: int) -> str:
    """What the assistant did for this message, or nothing when it only talked."""
    from nexusai.modules.agent import ui_stream
    from nexusai.modules.agent.chat_steps import NOT_STEPS

    stream = [
        json.loads(row["part"])
        for row in db.fetch_all("SELECT part FROM agent_parts WHERE turn = ? ORDER BY id", (turn,))
    ]
    if not any("toolName" in part for part in stream):
        return ""
    try:
        shown = ui_stream.assemble_messages([{"id": turn, "text": "", "parts": stream}])
    except KeyError, ValueError:
        # One damaged answer mustn't stop every night from here on.
        log.warning("night_shift_answer_unreadable", turn=turn)
        return ""
    parts = shown[-1]["parts"]
    calls, answer = [], ""
    for part in parts:
        kind = str(part.get("type", ""))
        if kind == "text":
            answer = str(part.get("text", "")).strip() or answer
        elif kind.startswith("tool-") and part.get("state") == "output-available":
            name = kind.removeprefix("tool-")
            if name not in NOT_STEPS:
                asked = json.dumps(part.get("input") or {}, ensure_ascii=False)[:ASKED_CHARS]
                output = " ".join(str(part.get("output") or "").split())[:RETURNED_CHARS]
                calls.append(f"Used {name} {asked}\nIt returned: {output}")
    if not calls:
        return ""
    return "\n".join([*calls[-MOST_CALLS:], f"Answered: {answer[:ANSWER_CHARS]}"])


def read_hidden_mail(db: Database, session: str) -> bool:
    """Whether the chat opened, or had attached, mail that's kept from the AI now. Being listed
    isn't enough: every chat with Posty is given the day, and one email of it filed away since kept
    all of them out (2026-12-23)."""
    threads: set[int] = set()
    messages: set[int] = set()
    for row in db.fetch_all(
        "SELECT kind, ref FROM agent_turn_sources WHERE opened = 1 AND turn IN"
        " (SELECT id FROM agent_turns WHERE session = ?)",
        (session,),
    ):
        ref = str(row["ref"])
        if row["kind"] == citations.MAIL and ref.isdigit():
            threads.add(int(ref))
        elif found := re.match(r"m:(\d+)", ref):
            messages.add(int(found.group(1)))
    for row in db.fetch_all(
        "SELECT attached FROM agent_turns WHERE session = ? AND attached != ''", (session,)
    ):
        threads |= {int(n) for n in re.findall(r"(?m)^Mail conversation (\d+):", row["attached"])}
    return bool(
        db.fetch_all(
            f"SELECT 1 FROM threads t WHERE {hidden_from_ai('t.category')} AND (t.id IN"  # noqa: S608
            " (SELECT value FROM json_each(?)) OR t.id IN (SELECT thread_id FROM messages"
            " WHERE id IN (SELECT value FROM json_each(?)))) LIMIT 1",
            (json.dumps(sorted(threads)), json.dumps(sorted(messages))),
        )
    )


HIDDEN_RUN = 6


def in_hidden(db: Database, words: str) -> bool:
    """Whether the message repeats mail that's kept from the AI, six words in a row.
    shortcut: shorter snatches aren't noticed; compare by meaning if one is ever found saved."""
    found = tokens(words.replace("_", " "))
    runs = [found[i : i + HIDDEN_RUN] for i in range(len(found) - HIDDEN_RUN + 1)]
    if not runs:
        return False
    hidden = hidden_from_ai("t.category")
    if not db.fetch_all(f"SELECT 1 FROM threads t WHERE {hidden} LIMIT 1"):  # noqa: S608
        return False
    return bool(
        db.fetch_all(
            "SELECT 1 FROM mail_search JOIN messages m ON m.id = mail_search.rowid"  # noqa: S608
            f" JOIN threads t ON t.id = m.thread_id WHERE mail_search MATCH ? AND {hidden} LIMIT 1",
            (" OR ".join(f'"{" ".join(run)}"' for run in runs),),
        )
    )


def others_speak(db: Database, session: str) -> bool:
    """Whether it's a room's chat, where what's typed may be anyone's."""
    return bool(db.fetch_all("SELECT 1 FROM agent_room_sessions WHERE session = ?", (session,)))


# Read


class _Note(BaseModel):
    answer: Literal["new", "same", "changed"]
    id: int | None = Field(None, description="With same or changed: the known note's number.")
    topic: Literal["me", "person", "project", "style", "habit"]
    text: str = Field(min_length=3, max_length=MOST_NOTE_CHARS)
    quote: str = Field(min_length=3, max_length=1000)
    guess: bool = Field(False, description="They didn't say it outright.")


class _SaveNotes(BaseModel):
    notes: list[_Note] = Field(description="Empty when nothing is worth noting.")


def known(ctx: Context, batch: Batch) -> list[MemoryRow]:
    """The notes that might already cover this: who they are and their style, then what recall
    finds. Suggestions count, so one isn't made twice."""
    rows = [r for r in memory_rows.listing(ctx) if r.status != "declined" and not r.expired]
    text = "\n".join(m.text for m in batch.messages)
    found = recall.rank(
        rows, text, None, recall.Memory(["*"], 0, 0), recall.meaning(text, MOST_KNOWN)
    )
    basics = [r for r in rows if r.topic in recall.BASICS][: MOST_KNOWN // 2]
    return list({r.id: r for r in (*basics, *found.ranked)}.values())[:MOST_KNOWN]


def read(ctx: Context, batch: Batch, shown: list[MemoryRow]) -> list[_Note]:
    """One call, one tool. An answer that isn't a note is dropped, never repaired."""
    db = ctx.bus.db
    notes = "\n".join(f"#{r.id} {r.text[:MOST_NOTE_CHARS]}" for r in shown) or "None yet."
    messages = "\n\n".join(m.text for m in batch.messages)
    task = (
        f"Already known:\n{untrusted(notes)}\n\n"
        f"What the person wrote, one message after another. […] is where something was left out:\n"
        f"{untrusted(messages)}"
    )
    result = gateway.call_model(
        ctx,
        agent=AGENT,
        session=None,
        layers=prompts_builder.build_layers(ctx.config, AGENT, context=["role"], db=db, tools=()),
        messages=[providers.Message("user", task)],
        tools=[
            providers.ToolSpec(
                "save_notes", "What's worth noting, if anything.", _SaveNotes.model_json_schema()
            )
        ],
        model_override=cards.model_of(db, AGENT),
    )
    found = []
    for call in result.tool_calls:
        listed = call.arguments.get("notes") if call.name == "save_notes" else None
        for item in listed if isinstance(listed, list) else []:
            try:
                found.append(_Note.model_validate(item))
            except ValidationError:
                log.info("night_shift_note_malformed")
    return found


class _Found(BaseModel):
    text: str = Field(min_length=3, max_length=MOST_NOTE_CHARS * 2)
    quote: str = Field(min_length=3, max_length=1000)
    id: int | None = Field(None, description="The known note this corrects, if any.")


class _SaveFound(BaseModel):
    notes: list[_Found] = Field(description="Empty when nothing is worth keeping.")


def read_work(ctx: Context, batch: Batch) -> list[_Found]:
    """The same for what the assistant did: a call of its own, so a small model sees one subject."""
    if not batch.work:
        return []
    material = "\n\n".join(work.text for work in batch.work)
    rows = [
        r
        for r in memory_rows.listing(ctx, status="active", kind="fact")
        if r.topic == memory_rows.FOUND and not r.expired
    ]
    near = recall.rank(
        rows, material, None, recall.Memory(["*"], 0, 0), recall.meaning(material, MOST_KNOWN)
    ).ranked[:MOST_KNOWN]
    shown = "\n".join(f"#{r.id} {r.text}" for r in near) or "None yet."
    result = gateway.call_model(
        ctx,
        agent=AGENT,
        session=None,
        layers=[gateway.Layer("Agent prompt", prompts_builder.packaged("night-found.md"))],
        messages=[
            providers.Message(
                "user",
                f"Already known:\n{untrusted(shown)}\n\nWhat the assistant did:\n"
                f"{untrusted(material)}",
            )
        ],
        tools=[
            providers.ToolSpec(
                "save_found", "What's worth keeping, if anything.", _SaveFound.model_json_schema()
            )
        ],
        model_override=cards.model_of(ctx.bus.db, AGENT),
    )
    ids = {r.id for r in near}
    found = []
    for call in result.tool_calls:
        listed = call.arguments.get("notes") if call.name == "save_found" else None
        for item in listed if isinstance(listed, list) else []:
            try:
                note = _Found.model_validate(item)
            except ValidationError:
                log.info("night_shift_note_malformed")
                continue
            if note.id is None or note.id in ids:
                found.append(note)
    return found


# Check


LINK = re.compile(r"\S*[/\\]\S*")


def _backs(work: Work, note: _Found) -> bool:
    """Whether the work holds the note: its quote word for word, its links letter for letter, and
    every name and number in it."""
    if not said(note.quote, work.text):
        return False
    return held(note.text, work.text)


def held(text: str, source: str) -> bool:
    """Whether every link, name and number in the text is in what it came from. What can't be told
    from a name counts as one: a note lost is better than a person nobody mentioned."""
    links = [link.strip(".,;:()[]<>\"'") for link in LINK.findall(text)]
    names = {w for name in NAMES.findall(LINK.sub(" ", text)) for w in tokens(name)}
    there = {*tokens(source), *CONNECTING, *LITTLE, *_starts(text, source)}
    return all(link in source for link in links) and names <= there


MONTHS = frozenset(name.casefold() for name in calendar.month_name if name)


def names_in(text: str) -> set[str]:
    """What makes two alike sentences different facts: names, numbers and months."""
    return {w for name in NAMES.findall(text) for w in tokens(name)} | (
        set(tokens(text)) & recall.DATES
    )


def says_same(first: str, second: str) -> bool:
    """The same note: textmatch alone also joins "releases in March" and "releases in April"."""
    return textmatch.same(first, second) and same_facts(first, second)


# How a note about a wish starts. Two ways to say it are no difference.
WISHES = frozenset({"asks", "wants", "prefers", "likes", "needs", "requests", "expects"})


def same_facts(first: str, second: str) -> bool:
    """The same names, numbers and months in the same order, and neither says the opposite: Ravi
    reporting to Ana isn't Ana reporting to Ravi."""
    shared = names_in(first) & names_in(second)
    if [w for w in tokens(first) if w in shared] != [w for w in tokens(second) if w in shared]:
        return False
    if bool(NEGATIVE.search(first)) != bool(NEGATIVE.search(second)):
        return False
    return all(
        name in CONNECTING | WISHES
        or name in set(tokens(other))
        or name in _first(text, tokens(other))
        for text, other in ((first, second), (second, first))
        for name in names_in(text)
    )


COUNTED = frozenset({"at", "has", "have"})


def disagree(first: str, second: str) -> bool:
    """Whether both can't hold: all the same but for one month, one time or count, or a "not".
    shortcut: any other change of heart is left as two notes; ask the model if they pile up."""
    one, two = tokens(first), tokens(second)
    apart = [n for n, (a, b) in enumerate(zip(one, two, strict=False)) if a != b]
    if len(one) == len(two) and len(apart) == 1:
        [at] = apart
        both = {one[at], two[at]}
        return both <= MONTHS or (
            all(word.isdigit() for word in both) and at > 0 and one[at - 1] in COUNTED
        )
    if bool(NEGATIVE.search(first)) == bool(NEGATIVE.search(second)):
        return False
    said_of = [
        {word.removesuffix("s") for word in content(NEGATIVE.sub(" ", text))}
        for text in (first, second)
    ]
    return bool(said_of[0]) and said_of[0] == said_of[1]


def _strong(floor: float) -> float:
    """Well above what a mere match scores, whatever the model's own scale is.
    shortcut: not measured on real notes yet; set it for each model once it is."""
    return floor + (1 - floor) * 0.6


def close_in_meaning(texts: list[str]) -> Callable[[int, int], bool]:
    """Whether two of these, by their places, mean the same. Never, when search by meaning is off."""
    from nexusai.modules.semantic import module as semantic

    engine = semantic.engine()
    try:
        scores = engine.alike(texts) if engine is not None else None
        floor = _strong(engine.active().min_score) if engine is not None else 1.0
    except Exception:  # noqa: BLE001 - meaning is off or closing: words alone decide
        log.info("night_shift_meaning_unavailable")
        scores = None
    if scores is None:
        return lambda i, j: False
    return lambda i, j: scores[i][j] >= floor


def _declined(ctx: Context, texts: list[str], no: list[str] | None = None) -> set[str]:
    """Which of these say what the person already said no to, by words or by meaning."""
    from nexusai.modules.semantic import module as semantic

    if no is None:
        no = [row.text for row in memory_rows.listing(ctx, status="declined")]
    found = {text for text in texts if any(textmatch.same(text, old) for old in no)}
    engine = semantic.engine()
    if engine is None or not no:
        return found
    for text in texts:
        try:
            scores = engine.similarity(text, no)
            floor = _strong(engine.active().min_score)
        except Exception:  # noqa: BLE001 - meaning is off or closing: words alone decide
            log.info("night_shift_meaning_unavailable")
            return found
        if scores and max(scores) >= floor:
            found.add(text)
    return found


def authors(db: Database, row: MemoryRow) -> set[str]:
    return {
        v["author"]
        for v in db.fetch_all("SELECT author FROM memory_versions WHERE memory = ?", (row.id,))
    }


def _persons(db: Database, row: MemoryRow) -> bool:
    """Theirs: they wrote it, or changed or answered it. A version from before authors were kept
    counts as theirs."""
    return row.source == "You" or bool(authors(db, row) & {memory_rows.PERSON, ""})


def _current(rows: list[MemoryRow], row: MemoryRow | None) -> MemoryRow | None:
    """The note that stands for this one now, when tidying joined them. One that was retired for
    disagreeing stands for itself: said again, it's the newer of the two."""
    into = next((r for r in rows if row and row.expired and r.id == row.replaced_by), None)
    return row if row is None or into is None or disagree(row.text, into.text) else into


# Save


def save(
    ctx: Context,
    run: int,
    batch: Batch,
    shown: list[MemoryRow],
    notes: list[_Note],
    found: list[_Found] | None = None,
) -> bool:
    """Checks and saves a batch's notes, and what its work found, with its cursor and the run's counts, all or nothing.
    False when the run has made as many notes as it may: the batch is read again next time, and
    what it already gave only adds evidence it has."""
    db = ctx.bus.db
    rules = guard.load_rules(ctx.config.home)
    ids = {row.id for row in shown}
    good: list[tuple[_Note, Said]] = []
    for note in notes:
        note.text = " ".join(note.text.split())
        source = next((m for m in batch.messages if said(note.quote, m.text)), None)
        if source is None or (note.answer != "new" and note.id not in ids):
            continue
        if not private(f"{note.text}\n{note.quote}", rules):
            good.append((note, source))
    backed: list[tuple[_Found, Work]] = []
    for finding in found or []:
        done = next((one for one in batch.work if _backs(one, finding)), None)
        if done is not None and not in_hidden(db, f"{finding.text} {finding.quote}"):
            backed.append((finding, done))
    declined = _declined(ctx, [note.text for note, _ in good] + [f.text for f, _ in backed])
    counts: Counter[str] = Counter(dropped=len(notes) - len(good) + len(found or []) - len(backed))
    room = True
    with ctx.bus.unit_of_work() as work:
        if not db.fetch_all("SELECT 1 FROM agent_sessions WHERE id = ?", (batch.session,)):
            return True  # Deleted while it was being read: nothing may point at it.
        saved = int(
            work.tx.execute("SELECT saved FROM night_runs WHERE id = ?", (run,)).fetchone()["saved"]
        )
        trusted = not others_speak(db, batch.session)
        for finding, done in backed:
            if saved >= MOST_NEW:
                room = False
                break
            what = (
                "dropped"
                if finding.text in declined
                else _save_found(ctx, work, batch, finding, done)
            )
            counts[what] += 1
            saved += what == "found"
        for note, source in good if room else ():
            if note.text in declined:
                counts["dropped"] += 1
                continue
            what = _save_one(ctx, work, batch, note, source, trusted, saved < MOST_NEW)
            if what == "full":
                room = False
                break
            counts[what] += 1
            saved += what in {"active", "proposed"}
        if room:
            _set_cursor(work.tx, f"chat:{batch.session}", batch.through)
            counts["batches"] += 1
        turns = {m.turn for m in batch.messages} | {done.turn for done in batch.work}
        _count(work.tx, run, len(turns) if room else 0, saved, counts)
        if turns:
            work.tx.execute(
                "UPDATE night_runs SET chats = json_insert(chats, '$[#]', ?) WHERE id = ?"
                " AND NOT EXISTS (SELECT 1 FROM json_each(chats) WHERE value = ?)",
                (batch.session, run, batch.session),
            )
    return room


def _save_found(ctx: Context, work: Any, batch: Batch, note: _Found, done: Work) -> str:
    """Kept as Posty would have kept it in the chat, by the same rules."""
    from nexusai.modules.agent import findings

    kept = findings.keep(
        ctx,
        note.text,
        source=cards.name(ctx.bus.db, AGENT),
        author=AGENT,
        evidence=[f"chat:{batch.session}#{done.turn} {' '.join(note.quote.split())}"],
        replaces=note.id,
        work=work,
    )
    return {"kept": "found", "changed": "changed", "known": "same"}.get(kept.outcome, "dropped")


def _count(tx: Any, run: int, read: int, saved: int, counts: Counter[str]) -> None:
    row = tx.execute("SELECT counts FROM night_runs WHERE id = ?", (run,)).fetchone()
    tx.execute(
        "UPDATE night_runs SET read = read + ?, saved = ?, counts = ? WHERE id = ?",
        (read, saved, json.dumps(Counter(json.loads(row["counts"])) + counts), run),
    )


def _with(old: list[str], new: list[str]) -> list[str]:
    """The newest evidence, each once."""
    return list(dict.fromkeys([*old, *new]))[-MOST_EVIDENCE:]


def _save_one(
    ctx: Context,
    work: Any,
    batch: Batch,
    note: _Note,
    source: Said,
    trusted: bool,
    room: bool,
) -> str:
    """One checked note: what became of it, or `full` when it would be one too many."""
    db = ctx.bus.db
    evidence = f"chat:{batch.session}#{source.turn} {' '.join(note.quote.split())}"

    def sure(text: str, topic: str) -> bool:
        return (
            trusted
            and not source.mixed
            and not note.guess
            and topic in {"me", "person", "project"}
            and outright(text, note.quote, source.text)
        )

    rows = sorted(memory_rows.listing(ctx), key=lambda r: r.expired)
    target = next((r for r in rows if r.id == note.id), None) if note.answer != "new" else None
    if note.answer == "changed" and target is not None and says_same(target.text, note.text):
        note.answer = "same"
    if note.answer != "same":
        target_same = _current(rows, next((r for r in rows if says_same(r.text, note.text)), None))
        if target_same is not None:
            target, note.answer = target_same, "same"
    if (
        note.answer == "same"
        and target is not None
        and target.expired
        and target.status == "active"
        and authors(db, target) == {AGENT}
        and not sure(target.text, target.topic)
    ):
        # Out of use, and only guessed at now: it waits as a suggestion.
        target, note.answer = None, "new"
    if note.answer == "same":
        if target is None or target.status == "declined" or _persons(db, target):
            return "dropped"
        # Said outright now, a suggestion of Night shift's own is a fact like any other.
        now_status = (
            "active"
            if target.status == "active"
            or target.kind == "fact"
            and authors(db, target) == {AGENT}
            and sure(target.text, target.topic)
            else "proposed"
        )
        if evidence in target.evidence and now_status == target.status:
            return "same"
        memory_rows.edit(
            ctx,
            target.id,
            target.version,
            author=AGENT,
            work=work,
            status=now_status,
            evidence=_with(target.evidence, [evidence]),
            **(BACK if target.expired else {}),
        )
        return "same"
    topic: MemoryTopic = note.topic
    kind: memory_rows.Kind = "instruction" if topic == "style" else "fact"
    status: memory_rows.Status = "active" if sure(note.text, topic) else "proposed"
    changes = target if note.answer == "changed" else None
    own = changes is not None and authors(db, changes) == {AGENT}
    if changes is not None and not own:
        # It disagrees with something Night shift didn't write, so it waits beside it.
        status = "proposed"
    if (
        own
        and target is not None
        and target.kind == kind
        and (status == "active" or target.status == "proposed")
    ):
        memory_rows.edit(
            ctx,
            target.id,
            target.version,
            author=AGENT,
            work=work,
            status=status,
            text=note.text,
            topic=topic,
            evidence=_with(target.evidence, [evidence]),
        )
        return "changed"
    if not room:
        return "full"
    memory_rows.write(
        ctx,
        text=note.text,
        kind=kind,
        source=cards.name(db, AGENT),
        author=AGENT,
        status=status,
        evidence=[evidence],
        topic=topic,
        merge=False,
        work=work,
    )
    return status


# What they did, grouped by code (night_groups.py)


@dataclass
class Group:
    """Things the person did that show one wish. Code has decided that they belong together, so
    the model only words it, and whatever it says is a suggestion."""

    part: NightPart
    material: str
    # `feedback:<id>` or `chat:<session>#<turn> words`, oldest first.
    evidence: list[str]
    # Where each cursor stands once this is saved.
    cursors: dict[str, object]
    topic: MemoryTopic = "style"
    kind: memory_rows.Kind = "instruction"
    agent: str = "all"
    account: str | None = None
    who: list[str] = field(default_factory=list)
    # What showed something different before: a suggestion made from it is reworded, not joined.
    before: list[str] = field(default_factory=list)
    # The same things now show more than they did, so what was made from them is reworded too.
    reworded: bool = False


CHAT_REF = re.compile(r"chat:[^#]+#(\d+)")
CHAT_OF = re.compile(r"chat:([^#]+)#\d+")


class _SaveNote(BaseModel):
    text: str = Field(description="One short sentence. Empty when there's no clear wish.")


def _refs(evidence: list[str]) -> set[str]:
    return {item.split(" ", 1)[0] for item in evidence}


def _made_from(rows: list[MemoryRow], evidence: list[str], topic: str) -> list[MemoryRow]:
    """The rows this evidence is already behind, those in use first."""
    refs = _refs(evidence)
    found = [r for r in rows if r.topic in {topic, ""} and refs & _refs(r.evidence)]
    return sorted(found, key=lambda r: r.expired)


def needs_words(ctx: Context, group: Group) -> bool:
    """Whether the model is asked. More of what a row already says is only added to it."""
    behind = _made_from(memory_rows.listing(ctx), group.evidence, group.topic)
    return group.reworded or not behind


def word(ctx: Context, group: Group) -> str:
    """One call, one tool, one sentence. The prompt is the part's own, so a small model sees one
    subject."""
    prompt = prompts_builder.packaged(f"night-{group.part}.md")
    result = gateway.call_model(
        ctx,
        agent=AGENT,
        session=None,
        layers=[gateway.Layer("Agent prompt", prompt)],
        messages=[providers.Message("user", untrusted(group.material))],
        tools=[
            providers.ToolSpec(
                "save_note", "What this shows, if clear.", _SaveNote.model_json_schema()
            )
        ],
        model_override=cards.model_of(ctx.bus.db, AGENT),
    )
    said_text = next(
        (c.arguments.get("text") for c in result.tool_calls if c.name == "save_note"), ""
    )
    return " ".join(said_text.split()) if isinstance(said_text, str) else ""


def _fits(ctx: Context, group: Group, text: str) -> bool:
    """Short, nothing private, nothing they said no to, and no name or number of its own."""
    if len(tokens(text)) < FEWEST_WORDS or len(text) > MOST_NOTE_CHARS:
        return False
    # The address it's about is masked like any other, but the row names it anyway.
    shown = text
    for address in group.who:
        shown = re.sub(re.escape(address), " ", shown, flags=re.I)
    if private(shown, guard.load_rules(ctx.config.home)):
        return False
    given = {*tokens(group.material), *CONNECTING, *tokens(text)[:1]}
    names = {w for name in NAMES.findall(shown) for w in tokens(name)}
    # Said no to for one sender says nothing about another.
    no = [
        r.text
        for r in memory_rows.listing(ctx, status="declined")
        if (r.agent, r.who) == (group.agent, group.who)
    ]
    return names <= given and not _declined(ctx, [text], no)


def save_group(ctx: Context, run: int, group: Group, text: str) -> bool:
    """Saves what a group shows with its cursors, all or nothing. False when the run has made as
    many notes as it may: the group is looked at again next time."""
    fits = bool(text) and _fits(ctx, group, text)
    with ctx.bus.unit_of_work() as work:
        saved = int(
            work.tx.execute("SELECT saved FROM night_runs WHERE id = ?", (run,)).fetchone()["saved"]
        )
        what = _save_group(ctx, work, group, text if fits else "", saved < MOST_NEW)
        if what == "full":
            return False
        for source, last in group.cursors.items():
            # Not reworded yet, so the new kind of change is still new next time.
            if source.endswith(":kinds") and group.reworded and not fits:
                continue
            _set_cursor(work.tx, source, last)
        counts = Counter({what: 1, "batches": 1})
        _count(work.tx, run, len(group.evidence), saved + (what == "proposed"), counts)
    log.info("night_shift_group", part=group.part, what=what, evidence=len(group.evidence))
    return True


def _save_group(ctx: Context, work: Any, group: Group, text: str, room: bool) -> str:
    db = ctx.bus.db
    turns = {int(found.group(1)) for item in group.evidence if (found := CHAT_REF.match(item))}
    if turns:
        there = db.fetch_all(
            "SELECT COUNT(*) AS n FROM agent_turns WHERE id IN (SELECT value FROM json_each(?))",
            (json.dumps(sorted(turns)),),
        )
        if there[0]["n"] < len(turns):
            return "dropped"  # A chat of these was deleted meanwhile: nothing may point at it.
    rows = memory_rows.listing(ctx)
    behind = _made_from(rows, group.evidence, group.topic)
    earlier = _made_from(rows, group.before, group.topic)
    if group.reworded and text:
        behind, earlier = [], behind
    if not behind and text:
        behind = sorted(
            (
                r
                for r in rows
                if (r.kind, r.agent, r.account, r.who)
                == (group.kind, group.agent, group.account, group.who)
                and says_same(r.text, text)
            ),
            key=lambda r: r.expired,
        )
    if behind:
        target = _current(rows, behind[0]) or behind[0]
        # Theirs, or something they said no to, is left as it is.
        if any(r.status == "declined" for r in behind) or _persons(db, target):
            return "same"
        evidence = _with(target.evidence, group.evidence)
        if evidence != target.evidence:
            memory_rows.edit(
                ctx, target.id, target.version, author=AGENT, work=work,
                status=target.status, evidence=evidence, **(BACK if target.expired else {}),
            )  # fmt: skip
        return "same"
    if not text:
        return "dropped"
    for old in earlier:
        if old.status == "proposed" and authors(db, old) == {AGENT}:
            memory_rows.edit(
                ctx, old.id, old.version, author=AGENT, work=work,
                status="proposed", text=text, evidence=group.evidence[-MOST_EVIDENCE:], **BACK,
            )  # fmt: skip
            return "changed"
    if not room:
        return "full"
    memory_rows.write(
        ctx,
        text=text,
        kind=group.kind,
        source=cards.name(db, AGENT),
        author=AGENT,
        status="proposed",
        agent=group.agent,
        account=group.account,
        who=group.who,
        evidence=group.evidence[-MOST_EVIDENCE:],
        topic=group.topic,
        merge=False,
        work=work,
    )
    return "proposed"


# The run


def _unfinished(db: Database) -> int | None:
    rows = db.fetch_all(
        "SELECT id FROM night_runs WHERE state IN ('running', 'paused') ORDER BY id DESC LIMIT 1"
    )
    return int(rows[0]["id"]) if rows else None


def nights(db: Database) -> list[NightRun]:
    """The latest nights, with what each one noted: the notes it wrote or reworded while it ran,
    without the ones they declined, undid or wrote over."""
    return [
        _night(db, row)
        for row in db.fetch_all(
            "SELECT * FROM night_runs WHERE kind = 'nightly' ORDER BY id DESC LIMIT ?",
            (NIGHTS_SHOWN,),
        )
    ]


def _night(db: Database, row: Any) -> NightRun:
    until = row["finished"] or memory_rows.now()
    notes, came_from = _noted(db, row["started"], until)
    chats = list(dict.fromkeys([*json.loads(row["chats"]), *came_from]))
    titles = {
        str(one["id"]): str(one["title"])
        for one in db.fetch_all(
            "SELECT id, title FROM agent_sessions WHERE id IN (SELECT value FROM json_each(?))",
            (json.dumps(chats),),
        )
    }
    tidied = [
        sum(json.loads(one["counts"]).values())
        for one in db.fetch_all(
            "SELECT counts FROM night_runs WHERE kind = 'tidy' AND started >= ? AND started <= ?",
            (row["started"], until),
        )
    ]
    return NightRun(
        id=row["id"],
        time=row["started"],
        state=row["state"],
        notes=notes,
        error=row["error"],
        finished=row["finished"],
        read=row["read"],
        chats=[NightChat(session=one, title=titles[one]) for one in chats if one in titles],
        tidied=sum(tidied),
    )


def _noted(db: Database, started: str, finished: str) -> tuple[list[NightNote], list[str]]:
    """What a night noted, and the chats those notes are from."""
    rows = db.fetch_all(
        "WITH said AS (SELECT memory, version, time, author,"
        " json_extract(snapshot, '$.text') AS text FROM memory_versions),"
        " wrote AS (SELECT v.memory, MIN(v.version) AS first, MAX(v.version) AS last FROM said v"
        " LEFT JOIN said p ON p.memory = v.memory AND p.version = v.version - 1"
        " WHERE v.author = ? AND v.time >= ? AND v.time <= ?"
        " AND (v.version = 1 OR v.text != p.text) GROUP BY v.memory)"
        " SELECT m.id, w.first, v.text, m.text AS now, m.status, m.evidence,"
        " EXISTS (SELECT 1 FROM said l WHERE l.memory = m.id AND l.version > w.last"
        " AND l.author != v.author) AS answered,"
        " EXISTS (SELECT 1 FROM said l WHERE l.memory = m.id AND l.version > w.last"
        " AND l.author != v.author AND l.text != v.text) AS rewritten"
        " FROM wrote w JOIN memory m ON m.id = w.memory"
        " JOIN said v ON v.memory = w.memory AND v.version = w.last"
        " WHERE m.status != 'declined' ORDER BY m.id DESC",
        (AGENT, started, finished),
    )
    kept = [row for row in rows if not row["rewritten"]]
    evidence = [item for row in kept for item in json.loads(row["evidence"])]
    return [
        NightNote(
            id=row["id"],
            text=row["text"],
            before=row["first"] - 1 or None,
            can_undo=not row["answered"] and row["now"] == row["text"],
            suggested=row["status"] == "proposed",
        )
        for row in kept
    ], [found.group(1) for item in evidence if (found := CHAT_OF.match(item))]


def waiting(db: Database) -> bool:
    """Whether a run has been asked for and hasn't started: the person is in a chat, or there's
    no model for now."""
    return bool(
        db.fetch_all(
            "SELECT 1 FROM trigger_runs t JOIN schedules s ON s.id = t.schedule"
            " WHERE s.kind = ? AND t.status = 'pending' LIMIT 1",
            (scheduler.NIGHT_KIND,),
        )
    )


EVERY_KEY = "night_every"
# When the person last set its time, so that time is kept even on a day it already ran.
MOVED_KEY = "night_moved"


def _default(db: Database, key: str) -> str | None:
    rows = db.fetch_all("SELECT value FROM agent_defaults WHERE key = ?", (key,))
    return str(rows[0]["value"]) if rows else None


def every(db: Database) -> int:
    """How many days from one run to the next: each one, until the person changes it."""
    return int(_default(db, EVERY_KEY) or 1)


def _earliest(db: Database) -> date | None:
    """The first day it may run again, or none when nothing holds it back. The clock still comes
    round every day, so a longer gap needs no schedule of its own."""
    rows = db.fetch_all(
        "SELECT MAX(started) AS last FROM night_runs WHERE state = 'done' AND kind = 'nightly'"
    )
    last = rows[0]["last"]
    if not last or last < (_default(db, MOVED_KEY) or ""):
        return None
    return datetime.fromisoformat(last).astimezone().date() + timedelta(days=every(db))


def _too_soon(db: Database) -> bool:
    earliest = _earliest(db)
    return earliest is not None and datetime.now().astimezone().date() < earliest


def next_run(db: Database) -> str | None:
    """When it runs next, or none while it's off."""
    rows = db.fetch_all(
        "SELECT next_run FROM schedules WHERE kind = ? AND enabled = 1", (scheduler.NIGHT_KIND,)
    )
    if not rows or not rows[0]["next_run"]:
        return None
    due = datetime.fromisoformat(rows[0]["next_run"]).astimezone()
    earliest = _earliest(db)
    if earliest is not None and due.date() < earliest:
        # The same time on the clock, whatever the clocks do in between.
        due = datetime.combine(earliest, due.time()).astimezone()
    return due.astimezone(UTC).isoformat()


def in_a_chat(db: Database) -> bool:
    """Whether the person is talking to an agent now, or was a moment ago. A chat waiting on
    their answer isn't one: it can wait all night."""
    recent = (datetime.now(UTC) - timedelta(seconds=QUIET_SECONDS)).isoformat()
    return bool(
        db.fetch_all(
            "SELECT 1 FROM agent_turns t JOIN agent_sessions s ON s.id = t.session"
            " WHERE t.origin = 'person' AND (t.created > ?"
            " OR (t.closed = 0 AND s.status != 'waiting')) LIMIT 1",
            (recent,),
        )
    )


class NightShift:
    """One run at a time, on its own thread, so it never holds up mail. Each batch is saved
    whole, so stopping between two loses nothing and a crash repeats one at most."""

    def __init__(
        self,
        ctx: Context,
        *,
        model_ready: Callable[[], bool],
        hold: Callable[[str], None],
        settle: Callable[[int, str, str | None], None],
    ) -> None:
        self.ctx = ctx
        self.model_ready = model_ready
        self.hold = hold
        self.settle = settle
        self.stopping = threading.Event()
        self.thread: threading.Thread | None = None

    def stop(self) -> None:
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(timeout=10)

    def start(self, queued: int, manual: bool = False) -> None:
        """Starts what's queued, or leaves it waiting while the person is in a chat."""
        db = self.ctx.bus.db
        if self.stopping.is_set() or (self.thread is not None and self.thread.is_alive()):
            return
        if not manual and _unfinished(db) is None and _too_soon(db):
            self.settle(queued, "skipped", None)
            return
        if in_a_chat(db):
            return
        with db.transaction() as tx:
            claimed = tx.execute(
                "UPDATE trigger_runs SET status = 'running' WHERE id = ? AND status = 'pending'",
                (queued,),
            ).rowcount
        if claimed:
            self.thread = threading.Thread(
                target=self._work, args=(queued, manual), daemon=True, name="night-shift"
            )
            self.thread.start()

    def _work(self, queued: int, manual: bool) -> None:
        try:
            run = self._open()
            try:
                outcome, error = self._batches(run, manual)
            except Exception as problem:
                if self.stopping.is_set():
                    return
                log.exception("night_shift_failed")
                outcome, error = "failed", str(problem) or type(problem).__name__
            if self.stopping.is_set():
                # Both rows stay `running`: the next start puts the work back in line.
                return
            self._close(run, outcome, error)
            self.settle(queued, "pending" if outcome == "paused" else outcome, error)
        except Exception:
            # The database closed under it as the app stopped; the next start carries on.
            log.exception("night_shift_interrupted")

    def _open(self) -> int:
        """The run that was paused or cut off, or a new one."""
        with self.ctx.bus.db.serialized():
            run = _unfinished(self.ctx.bus.db)
            with self.ctx.bus.unit_of_work() as work:
                work.emit("schedule.changed", {}, source="agent", trace_id=self.ctx.trace_id)
                if run is not None:
                    work.tx.execute("UPDATE night_runs SET state = 'running' WHERE id = ?", (run,))
                    return run
                cursor = work.tx.execute(
                    "INSERT INTO night_runs (kind, state, started) VALUES ('nightly', 'running', ?)",
                    (memory_rows.now(),),
                )
                return int(cursor.lastrowid or 0)

    def _close(self, run: int, outcome: Outcome, error: str | None) -> None:
        finished = None if outcome == "paused" else memory_rows.now()
        with self.ctx.bus.unit_of_work() as work:
            work.emit("schedule.changed", {}, source="agent", trace_id=self.ctx.trace_id)
            work.tx.execute(
                "UPDATE night_runs SET state = ?, finished = ?, error = ? WHERE id = ?"
                " AND state = 'running'",
                (outcome, finished, error, run),
            )

    def _batches(self, run: int, manual: bool) -> tuple[Outcome, str | None]:
        """Always in this order: what they corrected, its own notes that are wrong, old or double,
        what their chats said and found, then what they do again and again."""
        from nexusai.modules.agent import module, night_tidy, task_runs

        ctx = self.ctx
        # A task that got stuck goes on, or asks for the person.
        with suppress(CommandError):
            task_runs.sync(ctx, module.current())
        if stop := self._parts(run, manual, ("corrections",)):
            return stop
        if stop := self._stops(manual):
            return stop
        night_tidy.run(ctx)
        while True:
            if stop := self._stops(manual):
                return stop
            batch = next_batch(ctx)
            if batch is None:
                break
            shown = known(ctx, batch)
            nothing: list[_Note] = []
            notes = self._ask(partial(read, ctx, batch, shown), nothing) if batch.messages else []
            if notes is None:
                return "paused", None
            none: list[_Found] = []
            found = self._ask(partial(read_work, ctx, batch), none) if batch.work else []
            if found is None:
                return "paused", None
            if not save(ctx, run, batch, shown, notes, found):
                return "done", None
        if stop := self._parts(run, manual, ("habits", "drafts")):
            return stop
        row = ctx.bus.db.fetch_all("SELECT read FROM night_runs WHERE id = ?", (run,))[0]
        return ("done" if row["read"] else "skipped"), None

    def _parts(
        self, run: int, manual: bool, parts: tuple[NightPart, ...]
    ) -> tuple[Outcome, str | None] | None:
        """What they did rather than said, grouped by code. None to carry on with the rest."""
        from nexusai.modules.agent import night_groups

        ctx = self.ctx
        for part in parts:
            if not part_on(ctx, part):
                continue
            groups, through = night_groups.COLLECT[part](ctx)
            for group in groups:
                if stop := self._stops(manual):
                    return stop
                if not part_on(ctx, part):
                    break
                text: str | None = ""
                if needs_words(ctx, group):
                    text = self._ask(partial(word, ctx, group), "")
                if text is None:
                    return "paused", None
                if not save_group(ctx, run, group, text):
                    return "done", None
            else:
                # All of it was looked at, so none of it is again until there's something new.
                if through:
                    with ctx.bus.db.transaction() as tx:
                        _set_cursor(tx, part, through)
        return None

    def _stops(self, manual: bool) -> tuple[Outcome, str | None] | None:
        """Whether to stop here, between two batches."""
        if self.stopping.is_set():
            return "paused", None
        if not manual and not scheduler.built_in_on(self.ctx, AGENT):
            return "skipped", "Turned off"
        return ("paused", None) if in_a_chat(self.ctx.bus.db) else None

    def _ask[T](self, call: Callable[[], T], nothing: T) -> T | None:
        """What the model says, or None when there's no model for now. What it can't take is passed
        over: the same words would fail every night."""
        if not self.model_ready():
            return None
        for _ in range(2):
            try:
                return call()
            except providers.ModelResponseInvalid:
                continue
            except providers.ModelFlagged, providers.ModelContextExceeded, guard.GuardBlocked:
                break
            except (
                providers.ModelUnavailable,
                providers.ModelNotConfigured,
                gateway.DailyCapReached,
            ) as problem:
                self.hold(str(problem) or "The model isn't available.")
                return None
        log.info("night_shift_batch_passed_over")
        return nothing

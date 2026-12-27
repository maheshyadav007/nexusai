"""Briefs reach Today only through the brief agent's update_brief, never from what it replies."""

import json
import re
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from typing import Any

from nexusai.kernel.database import Migration
from nexusai.kernel.module import Context
from nexusai.modules.agent import citations
from nexusai.modules.agent import sources as source_names
from nexusai.modules.agent.kinds import address
from nexusai.modules.agent.prompt_data import untrusted
from nexusai.modules.mail import accounts
from nexusai.modules.mail.store import hidden_from_ai

MIGRATION = Migration(
    "agent_brief_artifacts_001",
    """
CREATE TABLE brief_inputs(turn INTEGER PRIMARY KEY, account TEXT NOT NULL, snapshot TEXT NOT NULL);
CREATE TABLE brief_artifacts(
 id INTEGER PRIMARY KEY, turn INTEGER NOT NULL UNIQUE, session TEXT NOT NULL, account TEXT NOT NULL,
 text TEXT NOT NULL, created TEXT NOT NULL, partial INTEGER NOT NULL DEFAULT 0, snapshot TEXT NOT NULL);
CREATE TABLE brief_artifact_feedback(
 artifact INTEGER PRIMARY KEY, rating TEXT, comment TEXT NOT NULL DEFAULT '', updated TEXT NOT NULL);
""",
)


# The brief keeps its citations, numbered, with the sources they point to.
SOURCES_MIGRATION = Migration(
    "agent_brief_sources_001",
    "ALTER TABLE brief_artifacts ADD COLUMN sources TEXT NOT NULL DEFAULT '[]';",
)
# The brief in its parts, so Today lays it out the same way every day. An older brief has none.
SECTIONS_MIGRATION = Migration(
    "agent_brief_sections_001",
    "ALTER TABLE brief_artifacts ADD COLUMN sections TEXT;",
)
# When code last changed a line during the day, so Today can say how far the brief reaches.
LIVE_MIGRATION = Migration(
    "agent_brief_live_001",
    "ALTER TABLE brief_artifacts ADD COLUMN updated TEXT;",
)
# The brief's parts in order; each holds lines with their matter.
PARTS = ("lead", "new", "open")
# A matter gets a new line during the day only when it can't wait for tomorrow's brief: it's
# waiting on the person and due within this many days.
ADD_WITHIN_DAYS = 2
STATE_WORDS = {
    "waiting_on_you": "waiting on you",
    "waiting_on_others": "waiting on others",
    "fyi": "worth knowing",
}
BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
REPLY_PREFIX = re.compile(r"^(?:(?:re|fwd?|aw|sv)\s*:\s*)+", re.IGNORECASE)
# Shorter subjects, like "Hi", would match bullets that aren't about them.
SUBJECT_MATCH_FROM = 8


def coverage(ctx: Context) -> str:
    """Whether the plate is complete, in a sentence: mail still coming in or being judged means
    the brief should say its picture is partial."""
    from typing import cast

    from nexusai.contracts.mail import GetMailStatus, MailStatus
    from nexusai.modules.mail import module as mail

    pending = ctx.bus.db.fetch_all(
        "SELECT COUNT(*) n FROM trigger_runs WHERE trigger='mail-received' AND status IN ('pending','running')"
    )[0]["n"]
    sync = cast(MailStatus, mail.get_status(GetMailStatus(), ctx))
    syncing = bool(sync.account and (sync.state != "live" or sync.backfill_remaining))
    if not pending and not syncing:
        return "Coverage: all mail is in and judged, so this is the whole picture."
    reasons = [
        f"{pending} emails are still being judged" if pending else "",
        "mail is still coming in" if syncing else "",
    ]
    # The app says this in a quiet line under the brief; in it, it would read as news.
    return (
        "Coverage: partial, because "
        + " and ".join(r for r in reasons if r)
        + ". The app notes this under the brief, so don't write it as a bullet."
    )


def _line(text: str) -> str:
    """One item, without the bullet a model may still put in front of it."""
    return BULLET.sub("", " ".join(text.split()))


def as_text(lead: str, new: list[str], still_open: list[str]) -> str:
    """The same brief as Markdown: for the next brief to read, and for the person's history."""
    parts = [lead]
    for heading, items in (("New", new), ("Still open", still_open)):
        if items:
            parts.append(f"**{heading}**\n" + "\n".join(f"- {item}" for item in items))
    return "\n\n".join(parts)


def save(ctx: Context, session: str, lead: str, new: list[str], still_open: list[str]) -> str:
    """The brief agent's update_brief. One brief per run: saving again in the same run replaces it."""
    turns = ctx.bus.db.fetch_all(
        "SELECT id FROM agent_turns WHERE session=? AND closed=0 ORDER BY id DESC LIMIT 1",
        (session,),
    )
    if not turns:
        return "There's no run to save this brief from."
    turn = turns[0]["id"]
    lead = " ".join(lead.split())
    new = [line for line in map(_line, new) if line]
    still_open = [line for line in map(_line, still_open) if line]
    text = as_text(lead, new, still_open)
    missing = uncited(ctx, text)
    cited = citations.Citations(ctx, turn)
    # One numbering across the parts, so [2] is the same email wherever it's cited. Each line
    # keeps the matter its email belongs to, so the line can follow that matter during the day.
    sections = {
        # The first line is a line like the rest, with its matter, so it follows the matter too.
        "lead": [{"text": cited.rewrite(lead), "matter": _matter_in(ctx, lead)}] if lead else [],
        "new": [{"text": cited.rewrite(line), "matter": _matter_in(ctx, line)} for line in new],
        "open": [
            {"text": cited.rewrite(line), "matter": _matter_in(ctx, line)} for line in still_open
        ],
    }
    shown = _text_of(sections)
    part = cited.part()
    sources = part[0]["data"]["sources"] if part else []
    inputs = ctx.bus.db.fetch_all("SELECT * FROM brief_inputs WHERE turn=?", (turn,))
    account = inputs[0]["account"] if inputs else accounts.current_account(ctx.config)
    # Chat and team runs have no plate of their own, so say now whether the picture is whole.
    data = inputs[0]["snapshot"] if inputs else coverage(ctx)
    pending = ctx.bus.db.fetch_all(
        "SELECT COUNT(*) n FROM trigger_runs WHERE trigger='mail-received' AND status IN ('pending','running')"
    )[0]["n"]
    partial = bool(pending) or data.startswith("Coverage: partial")
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "INSERT INTO brief_artifacts(turn,session,account,text,created,partial,snapshot,sources,sections)"
            " VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(turn) DO UPDATE SET text=excluded.text,"
            "created=excluded.created,partial=excluded.partial,sources=excluded.sources,"
            "sections=excluded.sections",
            (
                turn,
                session,
                account,
                shown,
                datetime.now(UTC).isoformat(),
                int(partial),
                data,
                json.dumps(sources),
                json.dumps(sections),
            ),
        )
        work.emit("brief.ready", {"turn": turn}, source="agent", trace_id=ctx.trace_id)
    saved = "Saved. It's at the top of their Today page now."
    if not missing:
        return saved
    # Saved anyway, so a brief is never lost to a missing marker. One more call fixes it.
    return (
        f"{saved}\n\nNote: these lines are about mail on the plate but have no marker. Add each "
        "marker straight after what it supports, then call update_brief again with the whole brief:\n"
        + "\n".join(missing)
    )


def since_yesterday() -> str:
    """The start of yesterday, local time, in UTC: what "done since yesterday" means to a person."""
    start = (datetime.now().astimezone() - timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return start.astimezone(UTC).isoformat()


def done_since(ctx: Context, since: str) -> list[dict[str, str]]:
    """What got finished since `since`, worked out by the app, so the brief never has to say it:
    tasks ticked, reminders that went off and matters closed. Newest first, each with its address."""
    db = ctx.bus.db
    found = [
        {
            "title": row["title"],
            "when": row["completed"],
            "why": row["looks_done"] or "",
            "address": address("task", row["id"]),
        }
        for row in db.fetch_all(
            "SELECT id, title, completed, looks_done FROM tasks WHERE status = 'done'"
            " AND proposed = 0 AND completed >= ?",
            (since,),
        )
    ]
    found += [
        {
            "title": row["title"],
            "when": row["completed"],
            "why": "Reminder done",
            "address": address("reminder", row["id"]),
        }
        for row in db.fetch_all(
            "SELECT id, title, completed FROM reminders WHERE proposed = 0 AND task IS NULL"
            " AND completed >= ?",
            (since,),
        )
    ]
    found += [
        {
            "title": row["title"],
            "when": row["time"],
            "why": "Matter done",
            "address": address("matter", row["matter"]),
        }
        for row in db.fetch_all(
            # Once per matter, and only if it wasn't opened again after its last done step.
            "SELECT e.matter, m.title, MAX(e.time) AS time FROM matter_events e"
            " JOIN matters m ON m.id = e.matter"
            " WHERE e.kind = 'done' AND e.time >= ? AND m.account = ?"
            " AND NOT EXISTS (SELECT 1 FROM matter_events r WHERE r.matter = e.matter"
            " AND r.kind = 'reopened' AND r.time >= (SELECT MAX(d.time) FROM matter_events d"
            " WHERE d.matter = e.matter AND d.kind = 'done'))"
            " GROUP BY e.matter",
            (since, accounts.current_account(ctx.config)),
        )
    ]
    return sorted(found, key=lambda item: item["when"] or "", reverse=True)


def _matter_in(ctx: Context, line: str) -> int | None:
    """The matter of the first thing a line cites, if it has one."""
    from nexusai.modules.agent import matters

    for found in citations.MARKER.finditer(line):
        kind, ref = found.group(1), found.group(2)
        if not ref.isdigit():
            continue
        if kind == citations.MATTER:
            return int(ref)
        if kind in (citations.MAIL, citations.TASK, citations.REMINDER):
            matter = matters.home(
                ctx.bus.db, "thread" if kind == citations.MAIL else kind, int(ref)
            )[0]
            if matter is not None:
                return matter
    return None


CITE = re.compile(r"\(#cite-(\d+)\)")


def cited_matter(ctx: Context, text: str, sources: list[dict[str, Any]]) -> int | None:
    """The matter of the first thing a saved line cites. Saved lines cite by number into the
    brief's sources, so the lead finds its matter when read, briefs saved before included."""
    from nexusai.modules.agent import matters

    numbered = {source.get("n"): source for source in sources}
    for found in CITE.finditer(text):
        source = numbered.get(int(found.group(1)))
        if not source or not str(source.get("ref", "")).isdigit():
            continue
        if source["kind"] == "matter":
            return int(source["ref"])
        if source["kind"] in ("mail", "task", "reminder"):
            kind = "thread" if source["kind"] == "mail" else source["kind"]
            matter = matters.home(ctx.bus.db, kind, int(source["ref"]))[0]
            if matter is not None:
                return int(matter)
    return None


def lead_lines(
    ctx: Context, sections: dict[str, Any], sources: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """The first line as a list of one line with its matter. A brief saved before 2026-12-05 kept
    it as plain text: its matter is found from what it cites."""
    lead = sections.get("lead")
    if isinstance(lead, str):
        return [{"text": tight(lead), "matter": cited_matter(ctx, lead, sources)}] if lead else []
    return lines_of(lead)


def _lead_text(sections: dict[str, Any]) -> str:
    lead = sections.get("lead")
    if isinstance(lead, str):
        return lead
    return " ".join(line["text"] for line in lines_of(lead))


# A citation sits against the word before it, as a footnote does, and a space a dropped citation
# left before a full stop goes (2026-12-05: "role" and its "4" were split across lines; "fraud ."
# showed).
BEFORE_CITE = re.compile(r"[ \t]+(?=\[\d+\]\(#cite-\d+\))")
BEFORE_STOP = re.compile(r"[ \t]+(?=[.,;:!?](?:\s|$))")


def tight(text: str) -> str:
    return BEFORE_STOP.sub("", BEFORE_CITE.sub("", text))


def lines_of(raw: Any) -> list[dict[str, Any]]:
    """A section's lines, whether saved as plain text or with their matter, each tidied."""
    lines = [item if isinstance(item, dict) else {"text": str(item)} for item in raw or []]
    return [{**line, "text": tight(str(line["text"]))} for line in lines]


def _text_of(sections: dict[str, Any]) -> str:
    return as_text(
        _lead_text(sections),
        [line["text"] for line in lines_of(sections["new"])],
        [line["text"] for line in lines_of(sections["open"])],
    )


def _cite(ctx: Context, sources: list[dict[str, Any]], thread: int) -> str:
    """The citation for an email, numbered as the brief already numbers it, or the next number."""
    for source in sources:
        if (
            source.get("kind") == citations.MAIL
            and source.get("ref") == str(thread)
            and source.get("n")
        ):
            return f"[{source['n']}](#cite-{source['n']})"
    found = source_names.describe(ctx, citations.MAIL, str(thread))
    if found is None:
        return ""
    number = max((int(source.get("n") or 0) for source in sources), default=0) + 1
    sources.append({**found.model_dump(), "n": number})
    return f"[{number}](#cite-{number})"


def _line_for(ctx: Context, matter: Any, sources: list[dict[str, Any]]) -> str:
    """A matter's line, filled in by code from what's known: its title, who moves next, its date,
    and what Posty said of its newest email. Tomorrow's brief writes it in its own words."""
    parts = [f"**{_plain(matter.title)}**", STATE_WORDS.get(matter.state, "")]
    if matter.due:
        with suppress(ValueError):
            parts.append(f"due {datetime.fromisoformat(matter.due[:10]):%a %-d %b}")
    thread = int(matter.latest.ref) if matter.latest else None
    if thread is not None:
        said = ctx.bus.db.fetch_all(
            "SELECT summary FROM triage_runs WHERE thread = ? AND status = 'done' AND summary != ''"
            " ORDER BY id DESC LIMIT 1",
            (thread,),
        )
        if said:
            parts.append(_plain(said[0]["summary"]).rstrip("."))
    text = " · ".join(part for part in parts if part) + "."
    cite = _cite(ctx, sources, thread) if thread is not None else ""
    return f"{text} {cite}".strip()


def _plain(text: str) -> str:
    """Mail-derived words as plain text, so they can't make a link or a citation of their own."""
    return " ".join(re.sub(r"[\[\]*_`<>]", "", text).split())


def follow(ctx: Context, matter: int, what: str | None = None) -> bool:
    """Keeps the brief on Today in step with one matter, with no model call. A line it has is
    rewritten when the matter changes, and goes when the matter is done. A matter it doesn't
    have gets a line only when it's waiting on the person and due soon. The morning run
    rewrites every line and sets the order again."""
    from nexusai.modules.agent import matters

    brief = latest(ctx)
    if not brief or not brief["sections"]:
        return False
    sections = json.loads(brief["sections"])
    sources = json.loads(brief["sources"] or "[]")
    sections["lead"] = lead_lines(ctx, sections, sources)
    for key in ("new", "open"):
        sections[key] = lines_of(sections.get(key))
    found = ctx.bus.db.fetch_all(
        f"SELECT m.* FROM matters m WHERE m.id = ? AND EXISTS (SELECT 1 FROM matter_threads t"  # noqa: S608
        f" JOIN threads h ON h.id = t.thread WHERE t.matter = m.id AND NOT {hidden_from_ai('h.category')})",
        (matter,),
    )
    now = datetime.now(UTC).isoformat()
    held = [(key, line) for key in PARTS for line in sections[key] if line.get("matter") == matter]
    state = matters.row(ctx, found[0]) if found else None
    # Its last to-do was ticked: the same as marking the matter done.
    if what == "finished" and state is not None and state.state == "done":
        what = "done"
    # Done or dismissed by the person from the brief: the line stays and says so, until morning.
    if held and what in {"done", "dismissed"} and state is not None:
        first = held[0][1]
        for key in PARTS:
            sections[key] = [
                # What it said before, so Undo can put it back as it was.
                {**line, "mark": what, "was": line.get("mark"), "was_at": line.get("at"), "at": now}
                if line is first
                else line
                for line in sections[key]
                if line.get("matter") != matter or line is first
            ]
        if state.state == "done":
            with ctx.bus.db.transaction() as tx:
                matters.finished(tx, matter)
        with ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "UPDATE brief_artifacts SET sections = ?, text = ?, updated = ? WHERE id = ?",
                (json.dumps(sections), _text_of(sections), now, brief["id"]),
            )
            work.emit("brief.ready", {"turn": brief["turn"]}, source="agent", trace_id=ctx.trace_id)
        return True
    # Undo brings the line back even when nothing in the matter was open to begin with: mail that
    # only informs leaves a matter with nothing to do, and its line can still be ticked.
    undo = what == "reopened" and bool(held) and held[0][1].get("mark") in {"done", "dismissed"}
    if state is None or (state.state == "done" and not undo):
        # A line marked done stays, crossed out, until the morning.
        if not held or (state is not None and held[0][1].get("mark") in {"done", "dismissed"}):
            return False
        for key in PARTS:
            sections[key] = [line for line in sections[key] if line.get("matter") != matter]
        # Gone from the brief because it's finished: it shows under Done since yesterday.
        if state is not None:
            with ctx.bus.db.transaction() as tx:
                matters.finished(tx, matter)
    elif held:
        # Tidied as saved lines are, or an unchanged line never matches and is marked as changed.
        text = tight(_line_for(ctx, state, sources))
        # Undone from the brief: the line goes back to how it was, not marked as changed.
        undone = held[0][1].get("mark") in {"done", "dismissed"}
        first = held[0][1]
        # One Undo sends several events: the first put the line back, and the rest leave it be.
        if (first["text"] == text and not undone) or first.get("undone_by") == ctx.trace_id:
            return False
        for key in PARTS:
            sections[key] = [
                # Undone, it reads exactly as it did; otherwise the app's line for it now.
                {
                    "text": first["text"] if undone else text,
                    "matter": matter,
                    "mark": first.get("was") if undone else "updated",
                    "at": first.get("was_at") if undone else now,
                    **({"undone_by": ctx.trace_id} if undone else {}),
                }
                if line is first
                else line
                for line in sections[key]
                if line.get("matter") != matter or line is first
            ]
    else:
        soon = (datetime.now().astimezone() + timedelta(days=ADD_WITHIN_DAYS)).strftime("%Y-%m-%d")
        if state.state != "waiting_on_you" or not state.due or state.due[:10] > soon:
            return False
        line = {
            "text": _line_for(ctx, state, sources),
            "matter": matter,
            "mark": "added",
            "at": now,
        }
        sections["new"] = [line, *sections["new"]]
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE brief_artifacts SET sections = ?, sources = ?, text = ?, updated = ? WHERE id = ?",
            (json.dumps(sections), json.dumps(sources), _text_of(sections), now, brief["id"]),
        )
        work.emit("brief.ready", {"turn": brief["turn"]}, source="agent", trace_id=ctx.trace_id)
    return True


def tick(ctx: Context, artifact: int, text: str, done: bool) -> bool:
    """Ticks off a line that cites nothing with a matter, or puts it back. False when it's no
    longer in the brief on Today."""
    brief = latest(ctx)
    if not brief or brief["id"] != artifact or not brief["sections"]:
        return False
    sections = json.loads(brief["sections"])
    sections["lead"] = lead_lines(ctx, sections, json.loads(brief["sources"] or "[]"))
    for key in ("new", "open"):
        sections[key] = lines_of(sections.get(key))
    line = next(
        (
            line
            for key in PARTS
            for line in sections[key]
            if line.get("matter") is None and line["text"] == text
        ),
        None,
    )
    if line is None:
        return False
    now = datetime.now(UTC).isoformat()
    line.update(mark="done" if done else None, at=now if done else None)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE brief_artifacts SET sections = ?, updated = ? WHERE id = ?",
            (json.dumps(sections), now, brief["id"]),
        )
        work.emit("brief.ready", {"turn": brief["turn"]}, source="agent", trace_id=ctx.trace_id)
    return True


def uncited(ctx: Context, text: str) -> list[str]:
    """Bullets that name a thread on the plate by its subject and cite nothing, each with the
    marker it needs, so a small model only has to copy it."""
    from nexusai.modules.agent import mail_agent

    plate = [*mail_agent.needs_them(ctx), *mail_agent.to_chase(ctx)]
    missing = []
    for line in text.splitlines():
        if not BULLET.match(line) or citations.MARKER.search(line):
            continue
        said = line.lower()
        for row in plate:
            subject = REPLY_PREFIX.sub("", row["subject"] or "").strip().lower()
            if len(subject) >= SUBJECT_MATCH_FROM and subject in said:
                missing.append(
                    f"- {citations.mark(citations.MAIL, row['id'])} for: {line.strip()[:80]}"
                )
                break
    return missing


def saved_in(ctx: Context, turn: int) -> bool:
    return bool(ctx.bus.db.fetch_all("SELECT 1 FROM brief_artifacts WHERE turn=?", (turn,)))


def current_layer(ctx: Context) -> str:
    """The brief on Today now, so the next one carries on from it rather than starting over."""
    brief = latest(ctx)
    if not brief:
        return "There's no brief yet. This is the first one."
    lines = [f"Written {_in_words(brief['created'])}."]
    if not brief["updated"] or not brief["sections"]:
        return " ".join(lines) + "\n" + untrusted(with_markers(brief["text"], brief["sources"]))
    # The app kept it in step with the mail after it was written. Each line it touched says so,
    # so the next brief doesn't mistake them for its own words or its own order.
    lines.append(
        f"The app kept it in step with new mail after that, last on {_in_words(brief['updated'])}, with no"
        " model: lines marked so were filled in by the app."
    )
    return (
        " ".join(lines) + "\n" + untrusted(with_markers(_annotated(ctx, brief), brief["sources"]))
    )


CITED_NUMBER = re.compile(r"\[(\d+)\]\(#cite-\1\)")


def with_markers(text: str, sources: str | None) -> str:
    """The brief as the model writes it: [mail:123] where Today shows a numbered citation, so
    the next brief copies markers, not numbers it can't use. A number with no source goes."""
    marks = {
        int(source["n"]): citations.mark(source["kind"], source["ref"])
        for source in json.loads(sources or "[]")
        if source.get("n") is not None
    }
    return CITED_NUMBER.sub(lambda match: marks.get(int(match.group(1)), ""), text)


def _in_words(moment: str) -> str:
    """ "Monday 14 December, 11:45 AM" in this computer's time, as the prompts write dates."""
    with suppress(ValueError):
        local = datetime.fromisoformat(moment).astimezone()
        return f"{local:%A} {local.day} {local:%B}, {local:%I:%M %p}".replace(" 0", " ")
    return moment


def _annotated(ctx: Context, brief: Any) -> str:
    """The brief as it stands, each line the app changed marked with what it did and when, and
    what was finished since it was written."""
    sections = json.loads(brief["sections"])
    said = {
        "added": "added by the app at {at}: it's waiting on them and due soon",
        "updated": "updated by the app at {at} from new mail",
    }

    def shown(line: dict[str, Any]) -> str:
        mark = said.get(line.get("mark") or "")
        return f"{line['text']} ({mark.format(at=line.get('at') or '')})" if mark else line["text"]

    ticked = []

    def left(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
        off = [line for line in lines if line.get("matter") is None and line.get("mark") == "done"]
        ticked.extend(off)
        return [line for line in lines if line not in off]

    lead = left(lead_lines(ctx, sections, json.loads(brief["sources"] or "[]")))
    parts = [" ".join(shown(line) for line in lead)]
    for heading, key in (("New", "new"), ("Still open", "open")):
        items = left(lines_of(sections.get(key)))
        if items:
            parts.append(f"**{heading}**\n" + "\n".join(f"- {shown(line)}" for line in items))
    finished = [item["title"] for item in done_since(ctx, brief["created"])]
    # Ticked with no matter to finish, so only its own line says it.
    finished += [line["text"] for line in ticked]
    if finished:
        parts.append("Finished since it was written, so no longer in it: " + "; ".join(finished))
    return "\n\n".join(parts)


def latest(ctx: Context) -> Any:
    account = accounts.current_account(ctx.config)
    rows = ctx.bus.db.fetch_all(
        "SELECT * FROM brief_artifacts a WHERE a.account=? ORDER BY a.created DESC,a.id DESC LIMIT 1",
        (account,),
    )
    return rows[0] if rows else None

"""What Night shift learns from what the person did (docs/NIGHT_SHIFT_PLAN.md §8, steps 3 to 5).
Code finds what belongs together; the fake model words each group, so a call it shouldn't have had
shows in `script.requests`."""

# ruff: noqa: F811
from collections.abc import Callable, Iterator
from itertools import count
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from nexusai.modules.agent import (
    drafts,
    gateway,
    mail_agent,
    memory_rows,
    night_shift,
    personalization,
)
from nexusai.modules.agent.providers import ModelRequest, TextChunk, ToolCall
from test_agent_work import (  # noqa: F401
    Script,
    app_config,
    client,
    connect,
    fake,
    triaged,
    wait,
)
from test_night_shift import ago, chat, ctx, night, rows, runs, sql

DAN, ANA = "dan@x.example", "ana@x.example"
GROUPS = "Call save_note once"


class Wording(Script):
    """Answers a group with the first sentence whose cue is in what it was sent."""

    def __init__(self) -> None:
        super().__init__()
        self.says: list[tuple[str, str]] = []
        self.before: Callable[[], None] | None = None

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        if GROUPS not in request.instructions:
            if "save_notes" in {tool.name for tool in request.tools}:
                yield ToolCall("n", "save_notes", {"notes": []})
                return
            yield from super().stream(request)
            return
        self.requests.append(request)
        if self.before:
            self.before()
        sent = request.messages[0].text
        text = next((said for cue, said in self.says if cue in sent), "")
        yield ToolCall("n", "save_note", {"text": text})


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Wording:
    found = Wording()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (found, "script-model"))
    return found


def email(subject: str = "Weekly report", category: str | None = None) -> int:
    with ctx().bus.db.transaction() as tx:
        cursor = tx.execute(
            "INSERT INTO threads (account, subject, subject_norm, last_date, category)"
            " VALUES ('me', ?, ?, ?, ?)",
            (subject, subject.lower(), ago(1), category),
        )
        return int(cursor.lastrowid or 0)


def mark(
    value: str = "low",
    sender: str = DAN,
    field: str = "importance",
    thread: int | None = None,
    old: str | None = "normal",
    **more: Any,
) -> str:
    """The person re-marks an email, as the app records it."""
    return personalization.observe(
        ctx(),
        "re-marked",
        "thread",
        str(thread or email(more.pop("subject", "Weekly report"))),
        account=more.pop("account", "me"),
        old=old,
        new=value,
        actor=more.pop("actor", "person"),
        refs={"field": field, "sender": sender},
        **more,
    )


def switch(client: TestClient, **parts: bool) -> dict[str, bool]:
    body = {"night_parts": parts}
    answer = client.post("/api/commands/schedules.setDefaults", json=body)
    assert answer.is_success, answer.text
    return answer.json()["night_parts"]  # type: ignore[no-any-return]


# Step 3: corrections


def test_the_same_correction_three_times_is_one_suggestion(
    client: TestClient, script: Wording, fake: FakeMail
) -> None:
    """The case the old three-corrections rule covered, through the app."""
    connect(client, fake)
    for number in range(3):
        fake.state.deliver(make_mail(subject=f"Habit {number}", message_id=f"<h{number}@x>"))
        thread = triaged(client, f"Habit {number}")["id"]
        move = {"id": thread, "category": "Legal"}
        assert client.post("/api/commands/thread.setCategory", json=move).is_success
    marks = wait(
        lambda: (
            (r := sql("SELECT id FROM feedback WHERE action = 're-marked'")) and len(r) == 3 and r
        ),
        "three corrections",
    )
    assert rows() == []  # Nothing by day any more.
    script.requests.clear()
    script.says = [("filed under Legal", "Wants mail like this filed under Legal")]
    assert night() == "done"
    [row] = rows()
    assert (row.status, row.kind, row.agent, row.topic) == (
        "proposed",
        "instruction",
        "mail",
        "style",
    )
    assert row.who == ["priya@example.com"] and row.account
    assert row.evidence == [f"feedback:{m['id']}" for m in marks]
    # Filing the sender's mail is the person's to set up; nothing is offered for it.
    assert client.post("/api/queries/suggestions.list", json={}).json()["suggestions"] == []
    # Nothing new, no call; and it has its own line on the meter.
    [request] = [r for r in script.requests if GROUPS in r.instructions]
    assert night() == "skipped" and script.requests[-1] is request
    assert sql("SELECT 1 FROM model_calls WHERE agent = 'night-shift'")


def test_one_off_corrections_give_none(client: TestClient, script: Wording) -> None:
    mark("low")
    mark("low")
    mark("low", sender=ANA)
    mark("resolved", field="status")
    # One email marked again and again is one email.
    same = email()
    for value in ("high", "low", "high"):
        mark(value, sender="zoe@x.example", thread=same)
    # An agent's own changes aren't the person's, and one taken back doesn't count.
    for _ in range(3):
        mark("high", sender="bot@x.example", actor="mail")
    taken = [mark("high", sender="eve@x.example") for _ in range(3)][0]
    personalization.observe(ctx(), "undone", "thread", "1", undo_of=taken, actor="person")
    # Two accounts are two mailboxes.
    for account in ("me", "me", "other"):
        mark("low", sender="kim@x.example", account=account)
    assert night() == "skipped"
    assert rows() == [] and not script.requests


def test_a_later_change_of_mind_breaks_the_pattern(client: TestClient, script: Wording) -> None:
    for value in ("low", "low", "low", "high"):
        mark(value)
    assert night() == "skipped" and not script.requests


def test_more_of_the_same_adds_evidence_without_a_call(client: TestClient, script: Wording) -> None:
    script.says = [("not important", "Wants these reports marked as not important")]
    first = [mark() for _ in range(3)]
    night()
    more = mark()
    assert night() == "done"
    [row] = rows()
    assert row.evidence == [f"feedback:{i}" for i in (*first, more)]
    assert len(script.requests) == 1


def test_a_new_wish_rewords_the_suggestion(client: TestClient, script: Wording) -> None:
    script.says = [
        ("marked as not important", "Wants these reports marked as not important"),
        ("marked as important", "Wants these reports marked as important"),
    ]
    for _ in range(3):
        mark("low")
    night()
    [before] = rows()
    now = [mark("high") for _ in range(3)]
    night()
    [row] = rows()
    assert (row.id, row.text) == (before.id, "Wants these reports marked as important")
    assert row.status == "proposed" and row.evidence == [f"feedback:{i}" for i in now]


@pytest.mark.parametrize("answer", ["yes", "no"])
def test_what_they_answered_is_left_alone(client: TestClient, script: Wording, answer: Any) -> None:
    script.says = [("not important", "Wants these reports marked as not important")]
    for _ in range(3):
        mark()
    night()
    decided = memory_rows.resolve(ctx(), rows()[0].id, answer)
    for _ in range(4):
        mark()
    night()
    assert rows() == [decided] and len(script.requests) == 1


def test_no_to_one_sender_isnt_no_to_another(client: TestClient, script: Wording) -> None:
    script.says = [("not important", "Wants these reports marked as not important")]
    for _ in range(3):
        mark()
    night()
    memory_rows.resolve(ctx(), rows()[0].id, "no")
    for _ in range(3):
        mark(sender=ANA)
    night()
    assert [(r.who, r.status) for r in rows()] == [([ANA], "proposed"), ([DAN], "declined")]


@pytest.mark.parametrize(
    "said",
    [
        "",
        "Legal",
        "Wants Orion mail marked as not important",  # A name nobody gave it.
        "Wants the 40 reports marked as not important",
        "Wants mail about their salary marked as not important",
        "Wants reports kept short. " * 20,
    ],
)
def test_a_wording_that_doesnt_hold_is_dropped(
    client: TestClient, script: Wording, said: str
) -> None:
    script.says = [("not important", said)]
    for _ in range(3):
        mark()
    assert night() == "done"
    assert rows() == []
    assert night() == "skipped" and len(script.requests) == 1


def test_corrections_on_mail_kept_from_the_ai_stay_out(client: TestClient, script: Wording) -> None:
    for _ in range(3):
        mark(thread=email("Nimbus merger", category="Automated"))
        mark(sender=ANA, thread=9999)  # Gone since.
    assert night() == "skipped" and not script.requests


def test_ten_a_night_counts_every_kind(client: TestClient, script: Wording) -> None:
    script.says = [("Sender", "Wants these reports marked as not important")]
    for number in range(12):
        for _ in range(3):
            mark(sender=f"s{number}@x.example")
    night()
    assert len(rows()) == 10
    night()
    assert len(rows()) == 12


def test_a_crash_between_groups_doubles_nothing(
    client: TestClient, script: Wording, monkeypatch: pytest.MonkeyPatch
) -> None:
    script.says = [("Sender", "Wants these reports marked as not important")]
    for sender in (DAN, ANA):
        for _ in range(3):
            mark(sender=sender)
    real = night_shift._set_cursor
    calls = iter([None, OSError("disk went away")])

    def dies(tx: Any, source: str, last: object) -> None:
        if source == "corrections" and (problem := next(calls, None)):
            raise problem
        real(tx, source, last)

    monkeypatch.setattr(night_shift, "_set_cursor", dies)
    assert night() == "failed" and [r.who for r in rows()] == [[DAN]]
    assert night() == "done"
    assert sorted(r.who[0] for r in rows()) == [ANA, DAN] and len(runs()) == 2


def test_corrections_have_their_own_switch(client: TestClient, script: Wording) -> None:
    script.says = [("Sender", "Wants these reports marked as not important")]
    listed = client.post("/api/queries/schedules.list", json={}).json()
    assert listed["night_parts"]["corrections"] is True
    for _ in range(3):
        mark()
    assert switch(client, corrections=False)["corrections"] is False
    assert night() == "skipped" and not script.requests
    assert switch(client, corrections=True)["corrections"] is True
    assert night() == "done" and len(rows()) == 1


def test_a_chat_deleted_while_it_is_read_leaves_nothing(
    client: TestClient, script: Wording, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = chat("I lead the PLM team")
    real = night_shift.read

    def read(*args: Any) -> Any:
        assert client.post("/api/commands/session.delete", json={"id": session}).is_success
        real(*args)
        note = {"answer": "new", "topic": "me", "text": "Leads the PLM team"}
        return [night_shift._Note.model_validate({**note, "quote": "I lead the PLM team"})]

    monkeypatch.setattr(night_shift, "read", read)
    assert night() == "skipped"
    assert rows() == [] and not sql("SELECT 1 FROM night_cursors WHERE source LIKE 'chat:%'")


# Step 4: repeated work


class Meaning:
    """Search by meaning: each cue a text has is a subject, and the same subject means the same."""

    CUES = (("status", "progress", "where we stand"), ("lunch", "food"))

    def active(self) -> Any:
        return type("Model", (), {"min_score": 0.8})()

    def is_ready(self) -> bool:
        return False

    def similarity(self, text: str, old: list[str]) -> list[float]:
        return self.alike([text, *old])[0][1:]

    def alike(self, texts: list[str]) -> list[list[float]]:
        about = [{n for n, c in enumerate(self.CUES) if any(w in t for w in c)} for t in texts]
        return [[0.95 if a & b else 0.85 for b in about] for a in about]


@pytest.fixture
def meaning(monkeypatch: pytest.MonkeyPatch) -> None:
    from nexusai.modules.semantic import module as semantic

    monkeypatch.setattr(semantic, "engine", lambda: Meaning())


FRIDAYS = (
    "Prepare the Friday status report",
    "Can you write up where we stand on PLM this week",
    "I need this week's progress summary for the leads",
)
HABIT = "Asks for a status report every week"


def test_three_requests_worded_differently_are_one_habit(
    client: TestClient, script: Wording, meaning: None
) -> None:
    script.says = [("status report", HABIT)]
    chats = [chat(text, days=22 - 7 * week) for week, text in enumerate(FRIDAYS)]
    chat("Order lunch for the team please", days=8)
    chat("Which food places are open nearby", days=1)
    assert night() == "done"
    [row] = rows()
    assert (row.text, row.status, row.kind, row.topic) == (HABIT, "proposed", "fact", "habit")
    turns = [sql("SELECT id FROM agent_turns WHERE session = ?", c)[0]["id"] for c in chats]
    assert row.evidence == [
        f"chat:{c}#{t} {text}" for c, t, text in zip(chats, turns, FRIDAYS, strict=True)
    ]
    [request] = script.requests
    assert "lunch" not in request.messages[0].text
    assert night() == "skipped" and len(script.requests) == 1
    # A fourth adds itself, and still no second call.
    chat("Prepare the status report", days=0.1)
    assert night() == "done"
    [row] = rows()
    assert len(row.evidence) == 4 and len(script.requests) == 1


def test_three_on_one_day_are_no_habit(client: TestClient, script: Wording, meaning: None) -> None:
    for text in FRIDAYS:
        chat(text)
    night()
    assert rows() == [] and not script.requests


def test_unrelated_requests_arent_joined(
    client: TestClient, script: Wording, meaning: None
) -> None:
    for days, text in enumerate((*FRIDAYS[:2], "Order lunch for the whole team", "Food for Monday's offsite")):  # fmt: skip
        chat(text, days=days + 1)
    # And one that's a bit of both joins neither group to the other.
    chat("Send the status report before lunch", days=6)
    night()
    for request in script.requests:
        sent = request.messages[0].text
        assert not ("where we stand" in sent and "offsite" in sent)


def test_with_meaning_off_the_same_words_still_count(client: TestClient, script: Wording) -> None:
    script.says = [("status report", HABIT)]
    for days in (1, 8, 15):
        chat("Prepare the Friday status report", "thanks", "ok do it", days=days)
    chat("Prepare the Friday lunch order", days=3)
    night()
    [row] = rows()
    assert row.text == HABIT and len(row.evidence) == 3 and len(script.requests) == 1


def test_private_or_pasted_requests_never_become_a_habit(
    client: TestClient, script: Wording
) -> None:
    for days in (1, 8, 15):
        chat("Remind me to take my evening medication", days=days)
        chat("> Please send the weekly budget numbers over", days=days)
        chat("Prepare the old quarterly review deck", days=days + 31)
    night()
    assert rows() == [] and not script.requests


def test_a_deleted_chat_behind_a_habit_doesnt_break_the_next_run(
    client: TestClient, script: Wording
) -> None:
    script.says = [("status report", HABIT)]
    chats = [chat("Prepare the Friday status report", days=days) for days in (15, 8, 2)]
    night()
    for session in chats:
        assert client.post("/api/commands/session.delete", json={"id": session}).is_success
    [row] = rows()
    assert set(row.evidence) == {"Prepare the Friday status report"}
    for days in (6, 5, 4):
        chat("Prepare the Friday status report", days=days)
    assert night() == "done"
    [row] = rows()
    assert len(row.evidence) == 4


def test_a_chat_deleted_while_its_habit_is_worded_leaves_nothing(
    client: TestClient, script: Wording
) -> None:
    script.says = [("status report", HABIT)]
    chats = [chat("Prepare the Friday status report", days=days) for days in (15, 8, 1)]
    script.before = lambda: client.post("/api/commands/session.delete", json={"id": chats[0]}).raise_for_status()  # type: ignore[assignment,return-value]  # fmt: skip
    assert night() == "done"
    assert rows() == []


def test_habits_have_their_own_switch(client: TestClient, script: Wording) -> None:
    script.says = [("status report", HABIT)]
    for days in (1, 8, 15):
        chat("Prepare the Friday status report", days=days)
    assert switch(client, habits=False) == {**switch(client), "habits": False}
    night()
    assert rows() == [] and not script.requests
    switch(client, habits=True)
    night()
    assert len(rows()) == 1


# Step 5: drafts

LONG = (
    "Hi Dan,\n\nThank you for sending the numbers over. I have gone through all of them and they"
    " look right to me, so please go ahead and share the report with the team when you can.\n\n"
    "Best regards,\nMe"
)
SHORT = "Hi Dan,\n\nThe numbers look right, please share the report.\n\nBest regards,\nMe"
uids = count(1000)
SHORTER = "Wants replies kept to a sentence or two"


def reply(
    drafted: str | None, sent: str, category: str | None = None, thread: int | None = None
) -> int:
    """Posty drafts a reply and the person sends this instead."""
    thread = thread or email(category=category)
    if drafted:
        drafts.remember(ctx(), thread, drafted)
    uid = next(uids)
    with ctx().bus.db.transaction() as tx:
        cursor = tx.execute(
            "INSERT INTO messages (account, folder, folder_role, uid, message_id, thread_id,"
            " subject, from_name, from_addr, to_json, cc_json, date, snippet, own_text, clean_text,"
            " text, read, flagged, signed) VALUES ('me', 'Sent', 'sent', ?, ?, ?, 'Re: Weekly',"
            " 'Me', 'me@x.example', '[]', '[]', ?, '', ?, ?, ?, 1, 0, 0)",
            (uid, f"<{uid}@x>", thread, ago(0), sent, sent, sent),
        )
        message = int(cursor.lastrowid or 0)
    mail_agent.handle_sent(ctx(), message, thread, f"sent-{message}")
    return thread


def asked(script: Wording) -> list[ModelRequest]:
    """Night shift's own calls. The Mail agent looks at what they sent too."""
    return [request for request in script.requests if GROUPS in request.instructions]


def edited() -> list[Any]:
    return sql("SELECT * FROM feedback WHERE action = 'edited' ORDER BY rowid")


def test_five_replies_shortened_the_same_way_are_one_style_note(
    client: TestClient, script: Wording
) -> None:
    script.says = [("made shorter: 5 of 5", SHORTER)]
    for _ in range(4):
        reply(LONG, SHORT)
    assert night() == "skipped" and rows() == []
    reply(LONG, SHORT)
    assert night() == "done"
    [row] = rows()
    assert (row.text, row.status, row.kind, row.topic, row.agent) == (
        SHORTER,
        "proposed",
        "instruction",
        "style",
        "all",
    )
    assert row.evidence == [f"feedback:{f['id']}" for f in edited()] and len(row.evidence) == 5
    assert "greeting" not in asked(script)[0].messages[0].text
    # A sixth adds itself with no call.
    reply(LONG, SHORT)
    night()
    assert len(rows()[0].evidence) == 6 and len(asked(script)) == 1


def test_one_off_edits_and_replies_sent_as_drafted_teach_nothing(
    client: TestClient, script: Wording
) -> None:
    for _ in range(5):
        reply(LONG, LONG + "\n\n-- \nMe, PLM\n")
        reply(None, SHORT)
        # Their own reply, not Posty's.
        reply(LONG, "Let's talk about this on Thursday instead, I'm away until then")
    assert not edited()
    reply(LONG, SHORT)
    reply(LONG, LONG.replace("Hi Dan,\n\n", ""))
    reply(LONG, LONG.replace("right", "good"))
    assert len(edited()) == 3
    assert night() == "skipped" and rows() == [] and not asked(script)


def test_only_the_reply_sent_from_a_draft_is_compared_with_it(
    client: TestClient, script: Wording
) -> None:
    # A few everyday words in common are no edit.
    reply(LONG, "Thank you, not right now")
    thread = reply(LONG, "Let's talk about this on Thursday instead, I'm away until then")
    # The draft went unused, so what they send there later has nothing to do with it.
    reply(None, SHORT, thread=thread)
    assert not edited() and not sql("SELECT 1 FROM agent_drafts")
    reply("Yes, Friday at noon works for me", "Friday at noon works")
    assert len(edited()) == 1


def test_a_rewording_that_failed_is_tried_again(client: TestClient, script: Wording) -> None:
    both = f"{SHORTER}, with no greeting"
    script.says = [("made shorter: 5 of 5", SHORTER)]
    for _ in range(5):
        reply(LONG, SHORT)
    night()
    for _ in range(6):
        reply(LONG, SHORT.replace("Hi Dan,\n\n", ""))
    night()
    assert [row.text for row in rows()] == [SHORTER]
    script.says = [("greeting taken out", both)]
    reply(LONG, SHORT.replace("Hi Dan,\n\n", ""))
    night()
    assert [row.text for row in rows()] == [both]


def test_a_new_kind_of_edit_rewords_the_suggestion(client: TestClient, script: Wording) -> None:
    both = f"{SHORTER}, with no greeting"
    script.says = [("greeting taken out", both), ("made shorter", SHORTER)]
    for _ in range(5):
        reply(LONG, SHORT)
    night()
    [first] = rows()
    for _ in range(6):
        reply(LONG, SHORT.replace("Hi Dan,\n\n", ""))
    night()
    [row] = rows()
    assert (row.id, row.text, row.status) == (first.id, both, "proposed")
    assert len(asked(script)) == 2


def test_edits_in_mail_kept_from_the_ai_stay_out(client: TestClient, script: Wording) -> None:
    for _ in range(5):
        reply(LONG, SHORT, category="Automated")
    assert night() == "skipped" and not asked(script)


def test_drafts_have_their_own_switch(client: TestClient, script: Wording) -> None:
    assert switch(client, drafts=False)["drafts"] is False
    for _ in range(5):
        reply(LONG, SHORT)
    assert not edited() and not sql("SELECT 1 FROM agent_drafts")
    switch(client, drafts=True)
    night()
    assert rows() == [] and not asked(script)


@pytest.mark.parametrize(
    ("new", "kinds"),
    [
        (SHORT, {"made shorter"}),
        (LONG.replace("Hi Dan,\n\n", ""), {"greeting taken out"}),
        (LONG.replace("Best regards,\nMe", "").strip(), {"sign-off taken out"}),
        (LONG.replace("right", "good"), set()),
    ],
)
def test_the_kinds_of_change(new: str, kinds: set[str]) -> None:
    assert drafts.changes(LONG, new) == kinds
    back = {"shorter": "longer", "taken out": "added"}
    turned = {k.replace(a, b) for k in kinds for a, b in back.items() if a in k}
    assert drafts.changes(new, LONG) == turned


def test_posty_remembers_what_it_drafted(
    client: TestClient, script: Wording, fake: FakeMail
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Numbers", body="Do these look right?"))
    thread = triaged(client, "Numbers")["id"]
    script.replies = [[TextChunk("Yes, they do.")]]
    answer = client.post("/api/commands/thread.draftReply", json={"id": thread})
    assert answer.is_success, answer.text
    assert sql("SELECT thread, body FROM agent_drafts") == [
        {"thread": thread, "body": answer.json()["body"]}
    ]


def test_a_draft_posty_changes_or_sends_itself_is_posty_wording(client: TestClient) -> None:
    thread = email()
    with ctx().bus.db.transaction() as tx:
        cursor = tx.execute(
            "INSERT INTO mail_drafts (body, updated) VALUES (?, ?)",
            (f'{{"thread_id": {thread}, "body": "old"}}', ago(0)),
        )
        draft = cursor.lastrowid
    drafts.remember(ctx(), thread, LONG)
    drafts.remember(ctx(), None, SHORT, draft)
    drafts.remember(ctx(), None, "A new email that answers nothing")
    assert sql("SELECT thread, body FROM agent_drafts") == [{"thread": thread, "body": SHORT}]

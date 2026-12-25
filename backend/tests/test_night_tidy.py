"""Nightly tidying of Night shift's own notes (docs/NIGHT_SHIFT_PLAN.md §8, step 6)."""

# ruff: noqa: F811
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.contracts.agent import MemoryRow
from nexusai.modules.agent import asks, memory_rows, night_shift, night_tidy
from test_agent_work import app_config, client  # noqa: F401
from test_night_groups import Meaning, Wording, script, switch  # noqa: F401
from test_night_shift import ago, chat, ctx, night, rows, sql


def noted(text: str, days: float = 1, status: Any = "active", **more: Any) -> MemoryRow:
    """A note as Night shift leaves one, last said this long ago."""
    row, _ = memory_rows.write(
        ctx(),
        text=text,
        kind=more.pop("kind", "fact"),
        source=more.pop("source", "Night shift"),
        author=more.pop("author", night_shift.AGENT),
        status=status,
        topic=more.pop("topic", "project"),
        evidence=more.pop("evidence", [f"chat:gone#1 {text}"]),
        merge=False,
        **more,
    )
    with ctx().bus.db.transaction() as tx:
        tx.execute("UPDATE memory SET updated = ? WHERE id = ?", (ago(days), row.id))
    return memory_rows.get(ctx(), row.id)


def tidy() -> dict[int, MemoryRow]:
    night()
    return {row.id: row for row in memory_rows.listing(ctx())}


def tidied() -> list[Any]:
    return sql("SELECT * FROM night_runs WHERE kind = 'tidy' ORDER BY id")


def test_duplicates_become_one_with_both_sets_of_evidence(
    client: TestClient, script: Wording
) -> None:
    guess = noted("PLM releases in March", 3, "proposed", evidence=["chat:a#1 PLM in March"])
    used = noted("PLM releases in March", 2, evidence=["chat:b#2 PLM releases in March"])
    # Its chat was deleted, so only the words are left.
    third = noted("Releases PLM in March", 1, evidence=["PLM goes out in March"])
    now = tidy()
    kept = now[used.id]
    assert kept.status == "active" and not kept.expired and kept.text == used.text
    assert set(kept.evidence) == {*guess.evidence, *used.evidence, *third.evidence}
    for gone in (guess, third):
        assert now[gone.id].expired and now[gone.id].replaced_by == used.id
        assert now[gone.id].text == gone.text and now[gone.id].evidence == gone.evidence
    assert [r.id for r in memory_rows.in_scope(ctx(), "session", None, None)] == [used.id]
    assert not script.requests
    [run] = tidied()
    assert (run["state"], run["read"], run["counts"]) == ("done", 3, '{"merged": 2}')


def test_notes_about_different_things_stay_apart(client: TestClient, script: Wording) -> None:
    noted("PLM releases in March with Ravi")
    noted("Orion releases in March with Ravi")
    noted("Ravi reports to Ana", topic="person")
    noted("Ana reports to Ravi", topic="person")
    noted("Prefers short replies", kind="instruction", who=["a@x.example"], status="proposed")
    noted("Prefers short replies", kind="instruction", who=["b@x.example"], status="proposed")
    before = memory_rows.listing(ctx())
    tidy()
    assert memory_rows.listing(ctx()) == before


def test_what_the_person_wrote_edited_or_answered_never_changes(
    client: TestClient, script: Wording
) -> None:
    text = "PLM releases in March"
    noted(text, 200, source="You", author="person")
    changed = noted(text, 200)
    memory_rows.edit(ctx(), changed.id, changed.version, text=text)
    answered = noted(text, 200, "proposed")
    memory_rows.resolve(ctx(), answered.id, "yes")
    memory_rows.resolve(ctx(), noted(text, 200, "proposed").id, "no")
    noted(text, 200, source="Posty", author="Posty")
    with ctx().bus.db.transaction() as tx:
        tx.execute("UPDATE memory SET updated = ?", (ago(200),))
    theirs = memory_rows.listing(ctx())
    for _ in range(2):
        noted(text, 1)
    now = tidy()
    assert [now[row.id] for row in theirs] == theirs
    assert len([r for r in now.values() if r.expired]) == 1


@pytest.mark.parametrize(
    ("older", "newer", "apart"),
    [
        ("PLM releases in March", "PLM releases in April", True),
        ("Their team has 8 people", "Their team has 9 people", True),
        ("Works on Fridays", "Doesn't work on Fridays", True),
        ("Works on Orion 2", "Works on Orion 3", False),
        ("Works with Ravi on PLM", "Works with Ana on PLM", False),
        ("Works on Mondays", "Works on Tuesdays", False),
    ],
)
def test_the_newer_of_two_that_disagree_is_used(
    client: TestClient, script: Wording, older: str, newer: str, apart: bool
) -> None:
    old, new = noted(older, 9), noted(newer, 1)
    now = tidy()
    assert not now[new.id].expired
    assert (now[old.id].expired, now[old.id].replaced_by) == (apart, new.id if apart else None)


def test_a_guess_never_retires_a_note_in_use(client: TestClient, script: Wording) -> None:
    used = noted("PLM releases in March", 9)
    noted("PLM releases in April", 1, "proposed")
    assert not tidy()[used.id].expired


def test_old_notes_expire_and_who_they_are_stays(client: TestClient, script: Wording) -> None:
    old = [
        noted("Nimbus is the new intranet", 91),
        noted("Wants tables in reports", 61, "proposed", kind="instruction", topic="style"),
        noted("Asks for lunch orders on Mondays", 61, "proposed", topic="habit"),
    ]
    kept = [
        noted("Swarm is the test farm", 89),
        noted("Leads the PLM team", 400, topic="me"),
        noted("Ravi is their manager", 400, topic="person"),
        noted("Wants short summaries", 59, "proposed", kind="instruction", topic="style"),
    ]
    now = tidy()
    assert all(now[row.id].expired for row in old)
    assert [now[row.id] for row in kept] == kept
    # An expired suggestion isn't asked about.
    assert {r.id for r in asks.pick(ctx())} == {kept[3].id}


def test_every_change_can_be_undone_and_stays_undone(client: TestClient, script: Wording) -> None:
    before = [
        noted("PLM releases in March", 3),
        noted("Releases PLM in March", 2),
        noted("The offsite is in June", 9),
        noted("The offsite is in July", 1),
        noted("Nimbus is the new intranet", 91),
    ]
    now = tidy()
    changed = [row for row in before if now[row.id].version != row.version]
    assert len(changed) == 4
    for row in changed:
        body = {"id": row.id, "version": now[row.id].version, "to_version": row.version}
        assert client.post("/api/commands/memory.restore", json=body).is_success
    after = {row.id: row for row in memory_rows.listing(ctx())}
    for row in before:
        same = {"version", "updated"}
        assert after[row.id].model_dump(exclude=same) == row.model_dump(exclude=same)
    # What they put back is theirs.
    again = tidy()
    assert [again[row.id] for row in changed] == [after[row.id] for row in changed]


def test_suggestions_that_mean_the_same_are_joined(
    client: TestClient, script: Wording, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nexusai.modules.semantic import module as semantic

    monkeypatch.setattr(semantic, "engine", lambda: Meaning())
    first = noted("Asks for a status report most weeks", 3, "proposed", topic="habit")
    second = noted("Wants a progress summary now and then", 2, "proposed", topic="habit")
    named = noted("Asks Ana for a status update", 2, "proposed", topic="habit")
    # In use, a likeness isn't enough.
    used = noted("The status page is public", 2)
    now = tidy()
    assert now[second.id].replaced_by == first.id
    assert not any(now[row.id].expired for row in (first, named, used))
    # The same habit seen again adds to the one that was kept.
    note = {"answer": "new", "topic": "habit", "text": second.text, "quote": "the progress summary"}
    monkeypatch.setattr(
        night_shift, "read", lambda *_: [night_shift._Note.model_validate({**note, "guess": True})]
    )
    chat("Do the progress summary please", days=0.1)
    night()
    after = {row.id: row for row in memory_rows.listing(ctx())}
    assert after[second.id].expired and len(after) == len(now)
    assert len(after[first.id].evidence) == 3


@pytest.mark.parametrize("sure", [True, False])
def test_an_expired_note_said_again_is_back(
    client: TestClient, script: Wording, monkeypatch: pytest.MonkeyPatch, sure: bool
) -> None:
    old = noted("Nimbus is the new intranet", 91)
    tidy()
    note = {"answer": "new", "topic": "project", "text": old.text, "quote": old.text}
    monkeypatch.setattr(
        night_shift,
        "read",
        lambda *_: [night_shift._Note.model_validate({**note, "guess": not sure})],
    )
    chat("Nimbus is the new intranet", days=0.1)
    night()
    now = {row.id: row for row in rows()}
    if sure:
        assert not now[old.id].expired and now[old.id].status == "active" and len(now) == 1
    else:
        [guess] = [row for row in now.values() if row.id != old.id]
        assert now[old.id].expired and guess.status == "proposed"


@pytest.mark.parametrize("how", ["said", "yes", "edited"])
def test_the_person_brings_an_expired_note_back(
    client: TestClient, script: Wording, how: str
) -> None:
    old = noted("Nimbus is the new intranet", 91, "active" if how == "said" else "proposed")
    now = tidy()[old.id]
    assert now.expired
    if how == "said":
        memory_rows.write(ctx(), text=old.text, kind="fact", source="You", status="active")
    elif how == "yes":
        memory_rows.resolve(ctx(), old.id, "yes")
    else:
        body = {"id": old.id, "version": now.version, "kind": "fact", "text": "Nimbus is the wiki"}
        body |= {"agent": "all", "expires_at": now.expires_at}
        assert client.post("/api/commands/memory.save", json=body).is_success
    [row] = memory_rows.listing(ctx())
    assert row.status == "active" and not row.expired and row.replaced_by is None


def test_only_when_its_switch_is_on(client: TestClient, script: Wording) -> None:
    noted("Nimbus is the new intranet", 91)
    assert switch(client, tidy=False)["tidy"] is False
    tidy()
    assert not tidied() and not rows()[0].expired
    switch(client, tidy=True)
    tidy()
    assert len(tidied()) == 1 and rows()[0].expired
    tidy()
    assert len(tidied()) == 1


def test_two_notes_are_compared_once_and_again_when_one_changes(
    client: TestClient, script: Wording, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second = noted("PLM releases in March"), noted("Orion releases in March")
    compared: list[tuple[str, str]] = []
    real = night_tidy.same_facts

    def same(one: str, two: str) -> bool:
        compared.append((one, two))
        return real(one, two)

    monkeypatch.setattr(night_tidy, "same_facts", same)
    tidy()
    assert len(compared) == 1
    tidy()
    assert len(compared) == 1
    memory_rows.edit(
        ctx(), second.id, second.version, author=night_shift.AGENT, status="active",
        text="Releases PLM in March",
    )  # fmt: skip
    assert tidy()[second.id].replaced_by == first.id


def test_what_agents_found_is_tidied_too_and_never_grows_old(
    client: TestClient, script: Wording
) -> None:
    more: dict[str, Any] = {"source": "Posty", "author": "Posty", "topic": "found"}
    link = noted("The PLM plan is at https://wiki.example/plm", 400, **more)
    again = noted("The PLM plan is at https://wiki.example/plm", 1, **more)
    theirs = noted("The PLM plan is at https://wiki.example/plm", 1, **more)
    memory_rows.edit(ctx(), theirs.id, theirs.version, text=theirs.text)
    now = tidy()
    assert not now[link.id].expired and now[again.id].replaced_by == link.id
    assert not now[theirs.id].expired


def test_a_note_changed_meanwhile_is_left_for_the_next_night(
    client: TestClient, script: Wording, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = noted("Nimbus is the new intranet", 91)
    real = night_tidy.plan

    def plan(own: list[MemoryRow], checked: dict[int, int]) -> Any:
        found = real(own, checked)
        memory_rows.edit(ctx(), old.id, old.version, text="Nimbus is the wiki")
        return found

    monkeypatch.setattr(night_tidy, "plan", plan)
    now = tidy()[old.id]
    assert now.text == "Nimbus is the wiki" and not now.expired and not tidied()

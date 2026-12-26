# ruff: noqa: F811 - pytest fixtures are imported and then named as arguments.
"""M5 Recall (IL-18, IL-22, IL-28, IL-31, IL-35): which rows a run is given, one ranker for all."""

from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from il_retrieval import score
from nexusai.modules.agent import recall
from nexusai.modules.agent.providers import ToolCall
from test_agent_work import (  # noqa: F401  (fixtures)
    Script,
    app_config,
    client,
    fake,
    run_tool,
    script,
)
from test_il_retrieval_set import TODAY

READS = {"mail": ["mail", "all"], "session": ["*"], "daily-prep": ["daily-prep", "all"]}
# The last kept score (IL-18): it may rise, never fall. Keyword alone, no embedder in the checks.
KEPT = 0.8


def row(identifier: Any, text: str, kind: str = "fact", agent: str = "all", **more: Any) -> Any:
    return SimpleNamespace(
        id=identifier, kind=kind, agent=agent, text=text, who=more.get("who", []),
        updated=more.get("updated", ""),
    )  # fmt: skip


def ranker(case: dict[str, Any], rows: list[dict[str, Any]]) -> list[str]:
    active = [
        row(r["id"], r["text"], r["kind"], r["agent"], who=r["who"])
        for r in rows
        if r["status"] == "active"
    ]
    memory = recall.Memory(READS.get(case["agent"], ["all", case["agent"]]), 12, 2000)
    senders = [case["sender"]] if case["sender"] else None
    return [r.id for r in recall.rank(active, case["input"], senders, memory).ranked]


def test_recall_scores_at_least_the_last_kept_score() -> None:
    kept, missed = score(ranker)
    print(f"retrieval score {kept:.2f} (today {TODAY}, kept {KEPT}); missed: {missed}")
    assert round(kept, 2) >= KEPT >= TODAY


def test_instructions_are_pushed_narrowest_first_and_over_the_limit_are_cut() -> None:
    """IL-35 and IL-28: a person over an agent over all, newer first; the rest recorded as cut."""
    rows = [
        row(1, "Swarm mail isn't important", "instruction", "mail", updated="2"),
        row(2, "Meera is always high", "instruction", "mail", who=["meera@x.com"], updated="1"),
        row(3, "Be brief", "instruction", "all", updated="3"),
    ]
    found = recall.rank(rows, "anything", ["meera@x.com"], recall.Memory(["mail", "all"], 2, 2000))
    assert [r.id for r in found.instructions] == [2, 1] and [r.id for r in found.cut] == [3]
    assert "1 more instructions were left out" in recall.header(found)


def test_a_row_about_someone_else_or_another_agent_is_not_given() -> None:
    rows = [
        row(1, "Arun owns modem bugs", who=["arun@x.com"]),
        row(2, "Brief: people first", "instruction", "daily-prep"),
    ]
    found = recall.rank(
        rows, "modem bugs", ["meera@x.com"], recall.Memory(["mail", "all"], 12, 2000)
    )
    assert found.pushed == [] and found.ranked == []


def test_meaning_finds_what_shares_no_word() -> None:
    """IL-31: "hiring" recalls a row for recruitment when meaning is on; keyword alone otherwise."""
    rows = [row(1, "Keep hiring mail out of Priority", "fact"), row(2, "Lunch is at noon")]
    memory = recall.Memory(["all"], 12, 2000)
    assert recall.rank(rows, "Recruitment update", None, memory).ranked == []
    by_meaning = recall.rank(rows, "Recruitment update", None, memory, meaning=[1])
    assert [r.id for r in by_meaning.ranked] == [1] and by_meaning.meaning


def test_facts_stay_within_the_files_budget() -> None:
    rows = [row(1, "modem " + "x" * 30), row(2, "modem " + "y" * 30)]
    found = recall.rank(rows, "modem", None, recall.Memory(["all"], 12, 40))
    assert len(found.facts) == 1


def test_every_agent_file_says_what_it_reads() -> None:
    """IL-33: Posty reads every scope; the Mail agent its own and everyone's."""
    assert "*" in recall.memory_of("session").reads
    assert set(recall.memory_of("mail").reads) == {"mail", "all"}
    assert set(recall.memory_of("daily-prep").reads) == {"daily-prep", "all"}
    assert set(recall.memory_of("computer").reads) == {"computer", "all"}


def test_read_memory_ranks_with_recall_and_marks_proposed_untrusted(
    client: TestClient, script: Script
) -> None:
    """IL-22."""
    said = "Remember that Arun owns the modem bugs and Priya runs the release."
    for text in ("Arun owns the modem bugs", "Priya runs the release"):
        write = {"text": text, "kind": "fact", "evidence": [said]}
        run_tool(client, script, ToolCall("w", "write_memory", write), said)
    _, told = run_tool(client, script, ToolCall("r", "read_memory", {"query": "modem"}), "x")
    assert "Arun owns" in told and "Priya" not in told
    _, told = run_tool(
        client, script, ToolCall("r", "read_memory", {"status": "proposed"}), "anything"
    )
    assert "Nothing found" in told or "<untrusted>" in told


def test_unmatched_facts_fill_the_room_left_newest_first() -> None:
    """A small memory is sent whole; matched facts still come first."""
    rows = [row(1, "Lunch is at noon"), row(2, "Arun owns the modem bugs")]
    found = recall.rank(rows, "modem", None, recall.Memory(["all"], 12, 2000))
    assert [r.id for r in found.facts] == [2, 1] and found.matched == ["modem"]


# Topics (IL-46, NIGHT_SHIFT_PLAN §6): the basics always, a project when it's named, habits never.
MEMORY = recall.Memory(["all"], 12, 2000)


def topical(identifier: Any, text: str, topic: str, updated: str = "") -> Any:
    found = row(identifier, text, updated=updated)
    found.topic = topic
    return found


def crowd(count: int = 200) -> list[Any]:
    return [
        row(f"n{n}", f"Status note {n} about the weekly report and the cafeteria", updated="9")
        for n in range(count)
    ]


def test_with_200_facts_who_they_are_is_in_every_request() -> None:
    rows = [
        *crowd(),
        topical("me", "Leads the PLM team in Bangalore", "me", updated="1"),
        topical("style", "Likes replies in three lines", "style", updated="1"),
    ]
    for text in ("", "Draft the weekly status report", "What's for lunch in the cafeteria?"):
        found = recall.rank(rows, text, None, MEMORY)
        assert {r.id for r in found.facts[:2]} == {"me", "style"}, text
        assert sum(len(r.text) for r in found.facts) <= 2000


def test_the_basics_keep_to_their_share() -> None:
    """Up to 600 of the 2,000 characters; what's over takes its chance with the rest."""
    basics = [topical(n, f"{n} " + "x" * 190, "me") for n in range(5)]
    found = recall.rank([*basics, *crowd()], "weekly report", None, MEMORY)
    assert [r.id for r in found.facts[:3]] == [0, 1, 2]
    assert found.facts[3].id not in {3, 4}


def test_a_project_comes_when_named_and_not_otherwise() -> None:
    rows = [
        topical("plm", "PLM: release in March, with Ravi and Ana", "project"),
        topical("ravi", "Ravi is their manager", "person"),
        topical("habit", "Asks for a PLM status report most Fridays", "habit"),
    ]

    def given(text: str, **more: Any) -> set[Any]:
        return {r.id for r in recall.rank(rows, text, None, MEMORY, **more).facts}

    assert given("Prepare the PLM status") == {"plm"}
    assert given("What did Ravi say?") == {"plm", "ravi"}
    # Sharing a common word or a month isn't naming it, and nor is merely being nearest in meaning.
    assert given("Write release notes for the March picnic") == set()
    assert given("Book a room", meaning=["plm", "ravi", "habit"]) == set()
    assert given("The product launch", meaning=["plm"], close=["plm"]) == {"plm"}


def test_a_note_comes_for_its_own_words_not_only_for_the_names_in_it() -> None:
    """Told who covers releases and where the EU tenants run, it said it didn't know, since the
    question had no name in it (benchmark, 2026-12-26)."""
    rows = [
        topical("cover", "Mina Roy is away until May, and Lee Park covers invoices", "person"),
        topical("where", "The US stores run on server bay-7", "found"),
        topical("template", "Use the offer template: https://wiki.example/offer", "found"),
        topical("shop", "Webshop: the new checkout goes live with Ana", "project"),
        *(topical(f"n{n}", f"Kim keeps list {n} of suppliers", "person") for n in range(5)),
    ]

    def given(text: str) -> set[Any]:
        return {r.id for r in recall.rank(rows, text, None, MEMORY).facts}

    assert given("Who do I ask about invoices this month?") == {"cover"}
    assert given("Which server are our American stores on?") == {"where"}
    # The first word of a sentence isn't a name that has to be said.
    assert given("I'm writing an offer. What do I start from?") == {"template"}
    # A project takes more than one word, and a word many notes have brings none.
    assert given("Is the checkout broken?") == set()
    assert given("When does the new checkout go out?") == {"shop"}
    assert given("Is there a list of suppliers?") == set()


def test_a_persons_note_comes_with_mail_from_them() -> None:
    note = topical("ravi", "Is their manager", "person")
    note.who = ["ravi@x.com"]
    assert recall.rank([note], "Lunch?", ["ravi@x.com"], MEMORY).facts == [note]


def test_write_memory_keeps_the_topic_and_an_edit_keeps_it_too(
    client: TestClient, script: Script
) -> None:
    said = "I lead the PLM team in Bangalore."
    call = {"text": "Leads the PLM team in Bangalore", "kind": "fact", "topic": "me"}
    run_tool(client, script, ToolCall("w", "write_memory", {**call, "evidence": [said]}), said)
    [saved] = client.post("/api/queries/memory.list", json={}).json()["rows"]
    assert (saved["topic"], saved["status"]) == ("me", "active")
    edited = client.post(
        "/api/commands/memory.save",
        json={
            "id": saved["id"],
            "version": saved["version"],
            "kind": "fact",
            "text": "Leads PLM in Bangalore",
            "agent": "all",
        },
    ).json()
    assert edited["topic"] == "me"

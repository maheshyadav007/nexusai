"""One shared folder per task tree, and long text kept whole instead of cut (2026-12-14).

Seen live (task 34, 2026-12-13): four debate reports were cut at 4,000 characters and rejected as
unfinished; the retries saved the rest in each member's own scratch folder, which the lead couldn't
open, so they were rejected again."""

from pathlib import Path

from nexusai.kernel.module import Context
from nexusai.modules.agent import team, tools
from test_task_holds import add_task, ctx, get  # noqa: F401


def on_task(ctx: Context, task: int, session: str) -> None:  # noqa: F811
    with ctx.bus.db.transaction() as tx:
        tx.execute("INSERT INTO team_task_sessions (task, session) VALUES (?, ?)", (task, session))


def test_a_lead_and_its_members_open_the_same_files_by_the_same_path(ctx: Context) -> None:  # noqa: F811
    lead = add_task(ctx, owner_session="stark-chat")
    member = add_task(ctx, parent=lead, owner="session", owner_session="jarvis-chat")
    on_task(ctx, lead, "stark-chat")
    on_task(ctx, member, "jarvis-chat")
    written = tools._resolve(ctx, "jarvis-chat", "debate/jarvis.md")
    assert written == tools._resolve(ctx, "stark-chat", "debate/jarvis.md")
    assert written.parent.parent.name == f"task-{lead}"
    # A chat on no task keeps its own scratch folder.
    assert tools._resolve(ctx, "posty-chat", "a.md").parent.name == "posty-chat"


def test_a_long_report_is_kept_whole_and_its_giver_gets_the_start_and_the_file(
    ctx: Context,  # noqa: F811
) -> None:
    task = add_task(ctx, owner_session="jarvis-chat", assigner_session="stark-chat")
    on_task(ctx, task, "jarvis-chat")
    tools._resolve(ctx, "jarvis-chat", "x").parent.joinpath("notes.md").write_text("n")
    report = "Thesis. " + "Argument. " * 5000 + "Balanced verdict."
    said = team.close(
        ctx,
        session="jarvis-chat",
        sender="session",
        task=task,
        action="report",
        outcome=report,
        evidence=["notes.md", "mail:3"],
    )
    assert said.startswith("Reported")
    row = get(ctx, task)
    saved = Path(row["outcome"].split("the whole of it is in ")[1].split(". Read on")[0])
    assert saved.read_text() == report
    assert len(row["outcome"]) < 5000 and "Cut" not in row["outcome"]
    evidence = row["evidence"]
    assert str(tools._resolve(ctx, "jarvis-chat", "notes.md")) in evidence and "mail:3" in evidence


def test_a_long_tool_answer_is_kept_whole_and_read_on_by_page(ctx: Context) -> None:  # noqa: F811
    text = "row\n" * 20000
    shown = team.keep_whole(ctx, "posty-chat", text, "results", "search.txt")
    path = Path(shown.split("the whole of it is in ")[1].split(". Read on")[0])
    assert path.read_text() == text
    assert shown.startswith(text[: team.PREVIEW_CHARS])
    assert f"offset={team.PREVIEW_CHARS}" in shown

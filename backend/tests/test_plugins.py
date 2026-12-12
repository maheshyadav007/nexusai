"""Agents, skills and prompts load from the built-in plugins exactly as they did from the old
card, prompt and skill folders (the golden file was written from the old code before the move)."""

import dataclasses
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import cards, mail_agent, plugins, prompts_builder, skills


@pytest.fixture
def client(config: Config) -> Iterator[TestClient]:
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as test:
        yield test


GOLDEN = json.loads((Path(__file__).parent / "fixtures" / "plugins_golden.json").read_text("utf-8"))


def renamed(text: str) -> str:
    """The golden record under today's tool names (renamed 2026-11-27, TOOLS_PLAN §5)."""
    import re

    from nexusai.modules.agent.tool_errors import RENAMED

    for old, new in RENAMED.items():
        text = re.sub(rf"\b{old}\b", new, text)
    return text


def renamed_all(names: list[str] | None) -> list[str] | None:
    from nexusai.modules.agent.tool_errors import RENAMED

    # A merge maps two old names onto one, so each name is counted once.
    return None if names is None else sorted({RENAMED.get(name, name) for name in names})


SOURCE = Path(plugins.__file__).parent / "builtin_plugins"


# Changed on purpose 2026-11-28, approved by the person knowing it re-judges mail: one
# save_preference tool for every instruction (docs/PREFERENCES_PLAN.md step 2), the Mail agent told
# that "Your instructions" come first, and the tool merges of TOOLS_PLAN §2: search by meaning into
# search_mail, the folder changes into update_mail_folders, and the install tools into install. Each pair is (the golden text, under today's tool names; the new).
INTERVIEW_SAVE_OLD = """Then save what you learned with save_preference, one call for each of these, all in the same step:
- about-me: their role and what they're working towards.
- importance: what's high and what's low for them, specifically, with names.
- senders: people and organizations, and how to treat each.
- categories: the areas their mail falls into, if they said.

Write only what they told you or confirmed, in their words. The person sees your exact words and agrees to each save. Each save adds to what that prompt already says, so send only the new lines. Use mode replace only when they changed or took back something already there, and then send the whole prompt as it should read."""
INTERVIEW_SAVE_NEW = """Then save what you learned, all in the same step:
- Their role and what they're working towards: remember, in one call.
- Each rule for their mail, one save_preference call each, for mail: what's high and what's low for them, with names; how to treat each person or organization; the areas their mail falls into, if they said.

Write only what they told you or confirmed, in their words, and quote their words as the evidence. They're saved at once and the person can undo any of them. When they change or take back something already saved, pass its id as replaces."""
MAIL_CONFIDENCE = "Record confidence and cite source_messages using IDs you actually read."
# Intelligence layer step 4 (2026-12-12): the Mail agent answers in_priority, and keeps no notes
# with learned; facts come back as proposed rows through write_memory (step 5).
LEARNED_OLD = (
    "- learned: only for a lasting fact you'd want next month, such as a new manager, project,"
    " customer or role. One short fragment per note with no subject or gendered word, like"
    ' "Interviewing with Recraft for a Staff ML role". It\'s kept at once, and they can remove it.'
    " Most mail shows nothing new, so leave it empty. When you're not judging an email, use"
    " remember for the same."
)
IN_PRIORITY_NEW = (
    "- in_priority: true when it belongs in their Priority list, by their instructions (follow"
    ' their own words, such as "mail with [x] in the subject in Priority for 20 days") or because'
    " it needs them soon. It's apart from importance. Give priority_reason in a few words, like"
    ' "you asked for [x] mail until Jan 1".'
)
PREFERENCE_PROMPT_EDITS: dict[str, tuple[tuple[str, str], ...]] = {
    "interview": ((INTERVIEW_SAVE_OLD, INTERVIEW_SAVE_NEW),),
    "daily-prep": (
        (
            "save it with remember so every later brief follows it.",
            "save it with save_preference for brief so every later brief follows it.",
        ),
    ),
    "session": (
        (
            "- A skill (a SKILL.md, or a folder with one): install.\n- A plugin, or a folder or file"
            " with MCP settings: install. Then add_servers once the person agrees.\n- One MCP server"
            " by its address, or pasted mcpServers settings: install.",
            "- A skill, a plugin, a folder, or pasted mcpServers settings: install, with what they"
            " gave. Then add_servers once the person agrees, if it brings servers.\n- One MCP server"
            " by its address: install with kind server.",
        ),
        (
            "2. Search before asking: search_mail, search_mail or search_documents to find what the"
            " person means.",
            "2. Search before asking: search_mail or search_documents, by words or by meaning, to"
            " find what the person means.",
        ),
        # 2026-12-02: asked about the guide, Posty searched the person's documents first.
        (
            "to find what the person means.",
            "to find what the person means. A question about NexusAI itself (how to do something"
            " in the app, what a setting, agent or feature does, why the app did something, a tool"
            " that failed) goes to the nexusai-guide skill instead: search_documents only finds"
            " the person's own files.",
        ),
    ),
    "mail": (
        (
            "search_mail or semantic_search for history,",
            "search_mail, by words or by meaning, for history,",
        ),
        (
            MAIL_CONFIDENCE,
            '"Your instructions" are the person\'s own: they come before everything in this'
            " prompt and every default, and when they conflict, follow theirs.\n\n"
            + MAIL_CONFIDENCE,
        ),
        # 2026-12-02 prompt audit (T3): suggest_category was never a tool. A prompt change only
        # re-queues mail being judged at that moment (mail_agent._record_current).
        (
            " You may suggest a new folder using suggest_category; only the person can accept it.",
            "",
        ),
        (LEARNED_OLD, IN_PRIORITY_NEW),
    ),
}
TRIGGER_PROMPT_EDITS: dict[str, tuple[tuple[str, str], ...]] = {
    "mail-learn-model": (
        (
            "\n\nUse learned for any lasting fact this shows: who they work with, what they're"
            " working on or towards, their interests, services and accounts they use, who they"
            " explicitly prioritize and which conversations they answer. What they wrote themselves"
            " says the most, so read their own messages closely. One short fragment per note, with"
            ' no subject and no gendered word, like "Interviewing with Recraft for a Staff ML'
            ' role". Most mail shows nothing new, so leave it empty then.',
            "",
        ),
    ),
    "mail-refile-model": (
        (
            "create tasks/reminders/drafts, propose new folders, or add learned facts.",
            "create tasks/reminders/drafts or propose new folders.",
        ),
    ),
    "mail-review-model": (
        (
            "propose_preference with the actual feedback IDs and narrow account/sender/topic scope."
            " A proposal does not change prompts before approval.",
            "save_preference for mail with the actual feedback IDs and narrow sender/topic scope."
            " It's a suggestion: nothing changes until the person keeps it.",
        ),
    ),
}


def edited(text: str, edits: tuple[tuple[str, str], ...]) -> str:
    for old, new in edits:
        assert text.count(old) == 1, old[:60]
        text = text.replace(old, new)
    return text


# What changed on purpose since the golden file was written: the Organizer folded into the lead
# (docs/AGENT_OWNERS_PLAN.md), so the lead's card and prompt took over its work.
FOLDED = "organizer"
# Added since: the Routines agent, which owns setting up routines (To do 1).
NEW_AGENT = "routines"
# 2026-12-02: the Computer agent, in its own built-in plugin, that the lead hands longer browser and
# desktop jobs to.
NEWER_AGENT = "computer"
LEAD_CAN_DO = "Adds, changes and clears your tasks and reminders, without duplicates"
LEAD_PROMPT_EDITS = (
    (
        "Before you create a category, rule, schedule, panel, memory note or draft, view what"
        " exists with its list tool (list_categories, list_rules, list_schedules, list_panels,"
        " list_memory, list_drafts).",
        "Before you create a task, reminder, category, rule, panel, memory note or draft, view what"
        " exists with its list tool (list_tasks, list_reminders, list_categories, list_rules,"
        " list_panels, list_memory, list_drafts).",
    ),
    (
        "## Pasted conversations\n",
        "## Tasks and reminders\n\nYou add, change, complete and remove the person's tasks and"
        " reminders yourself.\n- A thing to do gets a task. A moment to be reminded gets a reminder."
        " Never both for the same thing unless asked. Link it to the conversation with its thread id"
        ' when it comes from mail.\n- Use the person\'s local time, from "This run". Write due dates'
        ' as YYYY-MM-DD and reminder times as YYYY-MM-DDTHH:MM. Work out words like "tomorrow",'
        ' "Thursday" or "next week" from today\'s date.\n- If a date or time you need isn\'t given'
        " and can't be found in the mail, ask with ask_user. Don't invent one.\n- \"Remind me\" is"
        ' always a reminder, never a schedule, however often it repeats. "Every hour from 10 to 8'
        ' on weekdays" is one reminder: repeat interval, every_minutes 60, between 10:00-20:00,'
        " days weekdays.\n\n## Pasted"
        " conversations\n",
    ),
    (
        "| Adding, changing, completing or removing tasks and reminders |"
        " {{agent.organizer.handle}} |\n",
        "",
    ),
    (
        "## Pasted conversations\n",
        "## Adding skills, plugins and MCP servers\n\nUse the tool for it straight away, with the link,"
        " path or settings the person gave. Don't open or read the link with any other tool first:"
        " the tool fetches it and shows the person what's in it.\n- A skill (a SKILL.md, or a folder"
        " with one): propose_skill.\n- A plugin, or a folder or file with MCP settings:"
        " propose_plugin. Then add_plugin_servers once the person agrees.\n- One MCP server by its"
        " address, or pasted mcpServers settings: add_mcp_server.\n\n## Pasted conversations\n",
    ),
    (
        "| Anything about the brief on Today | {{agent.daily-prep.handle}} |\n",
        "| Anything about the brief on Today | {{agent.daily-prep.handle}} |\n| Work that should"
        ' run by itself, later or again: "every Friday, write my status" |'
        " {{agent.routines.handle}} |\n",
    ),
    (
        # The hand-over table is generated from the agents' descriptions now (cards.handovers).
        "| Work | Who |\n|---|---|\n| Filing or re-sorting many emails, or judging mail again |"
        " {{agent.mail.handle}} |\n| Anything about the brief on Today | {{agent.daily-prep.handle}}"
        ' |\n| Work that should run by itself, later or again: "every Friday, write my status" |'
        " {{agent.routines.handle}} |\n",
        "{{handovers}}\n",
    ),
    (
        "If what's needed is unclear, such as when a reminder should go off, ask the person first,"
        " then hand over.",
        "If what's needed is unclear, ask the person first, then hand over.",
    ),
)


def _golden_cards() -> dict[str, object]:
    expected = {k: v for k, v in GOLDEN["cards"].items() if k != FOLDED}
    lead = dict(expected["session"])
    can_do = list(lead["can_do"])
    lead["can_do"] = [*can_do[:-1], LEAD_CAN_DO, can_do[-1]]
    lead["may_assign_to"] = [
        *(a for a in lead["may_assign_to"] if a != FOLDED),
        NEW_AGENT,
        NEWER_AGENT,
    ]
    expected["session"] = lead
    return expected


def test_every_card_is_as_it_was() -> None:
    loaded = {}
    for card in cards._files().values():
        data = dataclasses.asdict(card)
        data.pop("version")
        # Added since: whether it reads mail from anyone. Only the Mail agent does.
        assert data.pop("untrusted_mail") is (card.id == "mail")
        # Added since: the model its file names. None of the built-in agents names one.
        assert data.pop("model") == ""
        # Added since (2026-12-05): whether the model is the person's choice in Settings.
        assert data.pop("model_chosen") is False
        # Added since (2026-12-02): its own switch on its plugin's page. On unless switched off.
        assert data.pop("enabled") is True
        # Added since (2026-12-06): subagents. Only the lead gives work to itself, 4 at once.
        lead_card = card.id == "session"
        assert data.pop("subagents") is lead_card
        assert data.pop("max_parallel") == (4 if lead_card else 0)
        assert (data.pop("task_budget"), data.pop("subagent_context")) == (0, ())
        loaded[card.id] = json.loads(json.dumps(data))
    assert loaded.pop(NEW_AGENT)["default"] is False
    newer = loaded.pop(NEWER_AGENT)
    assert newer["default"] is False and newer["may_assign_to"] == []
    assert newer["talks_to_person"] is False
    assert loaded == _golden_cards()
    # The team is listed in the same order as before.
    assert [c for c in cards._files() if c not in {NEW_AGENT, NEWER_AGENT}] == sorted(
        _golden_cards()
    )


def test_every_agent_prompt_is_byte_for_byte_the_same() -> None:
    """The record was refreshed on purpose for the Routines agent and a routine run's note, and
    for the skill-creator skill and the guide's routines page, when routines took skills
    (SKILLS_AND_ROUTINES_PLAN, 2026-12-02)."""
    # The prompt text is hashed into decision_context_version: a changed byte re-queues only mail
    # being judged at that moment, so every change here is on purpose.
    for agent, text in GOLDEN["agent_prompts"].items():
        if agent == FOLDED:
            continue
        if agent == "session":
            for old, new in LEAD_PROMPT_EDITS:
                assert text.count(old) == 1, old
                text = text.replace(old, new)
        # The Mail agent's prompt is hashed into its judgements, so its words never change.
        if agent != "mail":
            text = renamed(text)
        text = edited(text, PREFERENCE_PROMPT_EDITS.get(agent, ()))
        assert prompts_builder.agent_base(agent) == text, agent


def test_prompts_that_arent_an_agents_still_load_from_prompts() -> None:
    assert prompts_builder.agent_base("summary") == prompts_builder.packaged("summary.md")


def test_every_shipped_skill_is_as_it_was() -> None:
    folders = plugins.skill_folders()
    assert [folder.name for folder in folders] == [s["folder"] for s in GOLDEN["skills"].values()]
    for folder in folders:
        skill = skills.parse(skills._read_folder(folder), "built_in")
        # Whether it's turned off is the person's setting, not the skill's content (2026-12-02).
        found = {k: v for k, v in dataclasses.asdict(skill).items() if k != "off"}
        # Added since (2026-12-02): the servers a skill goes with. Only the integrations' skills.
        expected_with = {"browser-use": ["browser"], "windows-use": ["windows"]}
        expected_with["github-use"] = ["github"]
        assert list(found.pop("with_servers")) == expected_with.get(skill.name, [])
        # Added since (2026-12-02): a skill's arguments and their usual values. None built in.
        assert (list(found.pop("arguments")), found.pop("defaults")) == ([], {})
        assert json.loads(json.dumps(found)) == {
            k: v for k, v in GOLDEN["skills"][skill.name].items() if k != "folder"
        }


def test_every_mail_agent_run_prompt_is_as_it_was() -> None:
    assert plugins.prompt_names() == set(GOLDEN["triggers"])
    for name, text in GOLDEN["triggers"].items():
        text = edited(text, TRIGGER_PROMPT_EDITS.get(name, ()))
        assert plugins.prompt(name) == text
        assert mail_agent._template(name) == text.strip()


def test_a_card_version_comes_from_its_agent_file() -> None:
    files = plugins.agent_files()
    for card in cards._files().values():
        assert card.version == files[card.id].hash


def test_built_in_plugins_follow_the_format() -> None:
    names = {plugin.name for plugin in plugins.built_in()}
    assert names == {
        "nexusai",
        "mail",
        "brief",
        "meetings",
        "routines",
        # 2026-12-02: each integration with its skill, and the Computer agent.
        "browser",
        "windows",
        "github",
        "computer",
    }
    assert {p.name for p in plugins.built_in() if p.required} == {"nexusai", "mail"}
    for folder in SOURCE.iterdir():
        if not folder.is_dir():
            continue
        # A root plugin.json, so packaging never has to carry a hidden folder.
        assert (folder / "plugin.json").is_file(), folder.name
        assert not any(part.startswith(".") for p in folder.rglob("*") for part in p.parts[-1:])
        manifest = json.loads((folder / "plugin.json").read_text("utf-8"))
        assert manifest["name"] == folder.name and manifest["description"]
    for agent in plugins.agent_files().values():
        # Anthropic's two required fields, and only our own fields under nexusai.
        assert agent.front["name"] == agent.name and agent.description
        assert set(agent.front) <= {
            "name",
            "description",
            "nexusai",
            # 2026-12-02: an agent's own tools, as Anthropic's field (the Computer agent).
            "tools",
            "disallowedTools",
            "skills",
            "model",
            "effort",
            "maxTurns",
        }


def test_frontmatter_is_split_without_touching_the_body() -> None:
    front, body = plugins.split("---\nname: x\ndescription: y\n---\nline one\n\n---\nnot front\n")
    assert front == {"name": "x", "description": "y"}
    assert body == "line one\n\n---\nnot front\n"
    with pytest.raises(ValueError, match="frontmatter"):
        plugins.split("name: x\n")
    with pytest.raises(ValueError, match="closing"):
        plugins.split("---\nname: x\n")


def test_an_unknown_run_prompt_is_a_clear_error() -> None:
    with pytest.raises(FileNotFoundError, match="no-such"):
        plugins.prompt("no-such")


TOOLS_GOLDEN = json.loads(
    (Path(__file__).parent / "fixtures" / "tools_golden.json").read_text("utf-8")
)
ROUTINE_TOOLS = {"create_routine", "update_routine", "remove_routines", "run_routine"}
TASK_TOOLS = {
    "create_tasks", "update_tasks", "remove_tasks",
    "create_reminders", "update_reminders", "remove_reminders",
}  # fmt: skip


def test_every_agents_tools_are_as_they_were_but_for_the_organizer_fold() -> None:
    """Written from the old code before jobs.py. The only changes meant: the Organizer is gone and
    Posty keeps tasks and reminders itself, shown up front; the Mail agent's suggestion tools are
    its own job, so schedules no longer have them either."""
    from nexusai.modules.agent import team, tools

    for key, old in TOOLS_GOLDEN.items():
        agent, origin, has_email = key.split("|")
        if agent == "organizer":
            continue
        allowed = tools.allowed_for(agent, origin, has_email == "True")
        new_allowed = sorted(allowed) if allowed is not None else None
        expected_allowed = renamed_all(old["allowed"])
        # Added since (2026-12-02 prompt audit): the Brief writer's prompt saves wishes with it.
        if agent == "daily-prep" and expected_allowed is not None:
            expected_allowed = sorted({*expected_allowed, "save_preference"})
        assert new_allowed == expected_allowed, key
        if allowed is None:
            kept_out = set(
                tools.MAIL_AGENT_ONLY | tools.BRIEF_AGENT_ONLY | tools.withheld_for(agent)
            )
            expected = set(renamed_all(old["kept_out"]) or [])
            if agent == "session":
                expected -= TASK_TOOLS
            if agent == "scheduled":
                expected |= {"propose_task", "propose_reminder"}
            # Setting up routines is the Routines agent's job now.
            expected |= ROUTINE_TOOLS
            # Setup's group learning has its own tool (intelligence layer step 4, 2026-12-12).
            expected |= {"record_groups"}
            assert kept_out == expected, key
        shown = tools.shown_for(agent, has_email == "True")
        expected_shown = renamed_all(old["shown"])
        if agent in {"session", "scheduled"} and expected_shown is not None:
            expected_shown = sorted({*expected_shown, "create_tasks", "create_reminders"})
        # Added since (2026-12-02 prompt audit): a skill's files are readable from the first step.
        if expected_shown is not None:
            expected_shown = sorted({*expected_shown, "read_skill_file"})
        assert (sorted(shown) if shown is not None else None) == expected_shown, key
    assert team.TASK_ORIGIN in {key.split("|")[1] for key in TOOLS_GOLDEN}


def test_every_owned_job_has_one_owner_that_exists() -> None:
    from nexusai.modules.agent import jobs

    owned = jobs.owned_tools()
    assert set(owned) == {
        "record_triage", "record_groups", "save_what_i_learned", "propose_task", "propose_reminder",
        "list_open_work", "update_brief", *ROUTINE_TOOLS,
    }  # fmt: skip
    for job in jobs.OWNED:
        assert job.owner in cards._files(), job.name
    assert "organizer" not in cards._files()


def test_a_tool_of_another_agents_job_names_who_to_hand_it_to() -> None:
    from nexusai.modules.agent import jobs

    assert jobs.handed_over_tools("session") == {
        "record_triage": "mail", "record_groups": "mail", "save_what_i_learned": "mail",
        "list_open_work": "daily-prep", "update_brief": "daily-prep",
        **{tool: "routines" for tool in ROUTINE_TOOLS},
    }  # fmt: skip
    # Suggestions aren't handed over: the lead makes the task itself.
    assert not TASK_TOOLS & set(jobs.handed_over_tools("session"))
    assert "propose_task" in jobs.withheld_for("session")
    assert jobs.handed_over_tools("mail") == {
        "list_open_work": "daily-prep",
        "update_brief": "daily-prep",
        **{tool: "routines" for tool in ROUTINE_TOOLS},
    }


def test_the_organizers_chats_tasks_and_messages_become_the_leads(client: TestClient) -> None:
    """What the Organizer left behind is the lead's after the fold, so nothing has no agent."""
    from nexusai.modules.agent import module as agent

    db = agent.current().db
    now = "2026-11-20T10:00:00+00:00"
    with db.transaction() as tx:
        tx.execute(
            "INSERT INTO agent_sessions (id, title, agent, status, created, updated)"
            " VALUES ('org-chat', 'Task 3', 'organizer', 'idle', ?, ?)",
            (now, now),
        )
        tx.execute(
            "INSERT INTO team_tasks (objective, expected_output, done_criteria, assigner, owner,"
            " state, budget_tokens, created, updated)"
            " VALUES ('Add a task', 'Its id', 'It exists', 'session', 'organizer', 'working', 1000, ?, ?)",
            (now, now),
        )
        tx.execute(
            "INSERT INTO agent_channel (sender, recipient, text, time, sender_agent)"
            " VALUES ('organizer', 'session', 'Added task 4.', ?, 'organizer')",
            (now,),
        )
    fold = next(m for m in agent.agent_module.migrations if m.id == "agent_organizer_folded_001")
    with db.transaction() as tx:
        for statement in filter(None, (part.strip() for part in fold.sql.split(";"))):
            tx.execute(statement)
    assert db.fetch_all("SELECT agent FROM agent_sessions WHERE id = 'org-chat'")[0]["agent"] == (
        "session"
    )
    assert {r["owner"] for r in db.fetch_all("SELECT owner FROM team_tasks")} == {"session"}
    row = db.fetch_all("SELECT sender, sender_agent FROM agent_channel")[0]
    assert (row["sender"], row["sender_agent"]) == ("session", "session")


def test_the_leads_hand_overs_come_from_the_agents_descriptions(client: TestClient) -> None:
    from nexusai.modules.agent import module as agent

    db = agent.current().db
    table = cards.handovers(db, "session")
    lines = table.splitlines()
    assert lines[:2] == ["| Work | Who |", "|---|---|"]
    for other in ("mail", "daily-prep", "routines"):
        found = cards.card(db, other)
        assert found is not None
        row = next(line for line in lines if line.endswith(f"| {found.at} |"))
        assert " ".join(plugins.agent_files()[other].description.split()) in row
    built = prompts_builder.build_layers(agent.current().ctx.config, "session", db=db)
    prompt = next(layer.text for layer in built if layer.name == "Agent prompt")
    assert "{{handovers}}" not in prompt and "{{agent." not in prompt
    assert "re-sorting a folder or a month of mail" in prompt
    # Renaming an agent renames it in the table.
    client.post(
        "/api/commands/agent.rename",
        json={"id": "mail", "name": "Postmaster", "handle": "postmaster"},
    )
    assert "| @postmaster |" in cards.handovers(db, "session")


def test_each_agent_is_told_which_jobs_are_its_alone_and_whose_the_rest_are(
    client: TestClient,
) -> None:
    from nexusai.modules.agent import module as agent

    db = agent.current().db
    mail_block = cards.who_you_are(db, "mail")
    assert "Yours alone: reading each email and recording what it holds;" in mail_block
    assert (
        "Not yours: the brief on Today is @brief's; setting up work that runs by itself is @routines's."
        in mail_block
    )
    lead_block = cards.who_you_are(db, "session")
    assert "Yours alone" not in lead_block and "reading each email" in lead_block
    # Suggestions aren't handed over, so the lead isn't told to send them anywhere.
    assert "suggesting tasks and reminders" not in lead_block


def test_what_the_person_added_for_an_agent_is_their_instruction_not_its_job(
    config: Config,
) -> None:
    """Preferences step 1: the person's extra text ranks above the agent's prompt, and the text
    mail decisions are versioned by doesn't change, so nothing is judged again."""
    from nexusai.modules.agent import prompts_builder

    folder = config.home / "prompts" / "agents"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "session.md").write_text("Always answer in two lines.", "utf-8")
    layers = {layer.name: layer.text for layer in prompts_builder.build_layers(config, "session")}
    assert "Always answer in two lines." in layers["Your instructions"]
    assert "Always answer in two lines." not in layers["Agent prompt"]
    assert "These come before your agent prompt and every default" in layers["System prompt"]
    versioned = prompts_builder.agent_prompt(config.home, "session")
    assert versioned == prompts_builder.agent_base("session") + "\n\nAlways answer in two lines."

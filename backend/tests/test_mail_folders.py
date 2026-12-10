"""Folders as one tree: the promises made for it, each checked on made-up mail."""

from typing import Any

import pytest

from nexusai.contracts.mail import (
    CategoryName,
    FolderSplit,
    MailRule,
    MarkFolderRead,
    MergeCategories,
    PreviewRule,
    RuleActions,
    RuleCondition,
    RuleSet,
    SaveCategory,
    SetThreadCategory,
    SortCategory,
    SplitFolders,
    UpdateCategory,
)
from nexusai.contracts.settings import UpdateSettings
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.mail import folders, rules, sorting, store
from nexusai.modules.mail import module as mail
from nexusai.modules.settings.module import update_settings
from test_mail_organization import ctx  # noqa: F401
from test_mail_sorting import stored as stored_by


def stored(ctx: Context, subject: str, sender: str, body: str = "Done.\nCI") -> store.Stored:  # noqa: F811
    """Stored the way new mail is, through every rule, the folders' own included."""
    engine = mail.rule_engine(ctx, None)
    original = rules.Engine
    rules.Engine = lambda *_: engine  # type: ignore[assignment,misc]
    try:
        return stored_by(ctx, subject, sender, body)
    finally:
        rules.Engine = original  # type: ignore[misc]


def thread_of(ctx: Context, result: store.Stored) -> Any:  # noqa: F811
    return ctx.bus.db.fetch_all("SELECT * FROM threads WHERE id = ?", (result.thread,))[0]


def listed(ctx: Context, name: str) -> set[int]:  # noqa: F811
    found = store.list_threads(ctx.bus.db, "test", "all", name, None, 100)
    return {row.id for row in found.threads}


def in_view(ctx: Context, view: str) -> set[int]:  # noqa: F811
    found = store.list_threads(ctx.bus.db, "test", view, None, None, 100)
    return {row.id for row in found.threads}


def folder(ctx: Context, name: str) -> Any:  # noqa: F811
    row = folders.find(ctx.bus.db, name)
    assert row is not None
    return row


def by_sender(name: str, sender: str, reads: bool = True) -> SaveCategory:
    return SaveCategory(
        name=name,
        mode="exact",
        conditions=[RuleCondition(field="sender_exact", value=sender)],
        ai_reads=reads,
        in_priority=False,
    )


def test_a_parent_shows_its_own_mail_and_everything_under_it(ctx: Context) -> None:  # noqa: F811
    mail.save_category(by_sender("Projects", "lead@work.example"), ctx)
    mail.save_category(
        by_sender("Alpha", "alpha@work.example").model_copy(update={"parent": "Projects"}), ctx
    )
    mail.save_category(
        by_sender("Deep", "deep@work.example").model_copy(update={"parent": "Alpha"}), ctx
    )
    own = stored(ctx, "Plan", "lead@work.example", "Here.")
    child = stored(ctx, "Alpha", "alpha@work.example", "Here.")
    grandchild = stored(ctx, "Deep", "deep@work.example", "Here.")
    assert listed(ctx, "Projects") == {own.thread, child.thread, grandchild.thread}
    assert listed(ctx, "Alpha") == {child.thread, grandchild.thread}
    assert listed(ctx, "Deep") == {grandchild.thread}
    # Counted the same as what opens, and marked read the same way.
    assert store.list_threads(ctx.bus.db, "test", "all", "Projects", None, 100).total == 3
    mail.mark_folder_read(MarkFolderRead(folder="all", category="Alpha"), ctx)
    unread = {
        row["id"] for row in ctx.bus.db.fetch_all("SELECT id FROM threads WHERE unread_count > 0")
    }
    assert unread == {own.thread}
    # Each email still says which folder it's in.
    assert thread_of(ctx, grandchild)["category"] == "Deep"


def test_the_two_homes_hold_each_side_and_nothing_archived(ctx: Context) -> None:  # noqa: F811
    mail.save_category(by_sender("Friends", "kim@else.example"), ctx)
    mail.save_category(by_sender("Tools", "ci@tools.example", reads=False), ctx)
    read = stored(ctx, "Dinner", "kim@else.example", "Come over?")
    kept = stored(ctx, "Build passed", "ci@tools.example")
    loose = stored(ctx, "Hello", "ann@new.example", "Are you free?")
    assert thread_of(ctx, kept)["category"] == "Tools" and kept.skip_agent
    assert not read.skip_agent
    assert in_view(ctx, "reads") == {read.thread, loose.thread}
    assert in_view(ctx, "kept") == {kept.thread}
    # The catch-all of Kept from the AI is there too, though it's never listed.
    with ctx.bus.db.transaction() as tx:
        tx.execute("UPDATE threads SET category = 'Automated' WHERE id = ?", (loose.thread,))
    assert in_view(ctx, "kept") == {kept.thread, loose.thread}
    with ctx.bus.db.transaction() as tx:
        tx.execute("UPDATE threads SET in_inbox = 0, in_archive = 1 WHERE id = ?", (kept.thread,))
    assert in_view(ctx, "kept") == {loose.thread}
    counts = store.unread_counts(ctx.bus.db, "test")
    assert counts["reads"] == 1 and counts["kept"] == 1


def test_names_are_unique_anywhere_whatever_their_case(ctx: Context) -> None:  # noqa: F811
    mail.save_category(by_sender("Invoices", "bills@shop.example"), ctx)
    mail.save_category(by_sender("Projects", "lead@work.example"), ctx)
    mail.save_category(
        by_sender("Alpha", "alpha@work.example").model_copy(update={"parent": "Projects"}), ctx
    )
    with pytest.raises(CommandError, match="already a folder called Alpha, under Projects"):
        mail.save_category(by_sender("alpha", "other@work.example"), ctx)
    with pytest.raises(CommandError, match="already a folder called Invoices, in Read by Posty"):
        mail.update_category(UpdateCategory(name="Alpha", new_name="INVOICES"), ctx)
    with pytest.raises(CommandError, match="already a part of your mail"):
        mail.save_category(by_sender("Kept from the AI", "x@y.example"), ctx)
    with pytest.raises(CommandError):
        mail.save_category(by_sender("A/B", "x@y.example"), ctx)
    # Sorting a sender into a new folder on the Sort page goes through the same check.
    sorting.move_sender(ctx, "z@tools.example", reads=True, folder="Bills")
    with pytest.raises(CommandError, match="already a folder called Bills"):
        mail.save_category(by_sender("BILLS", "q@y.example"), ctx)
    # A sender put in a folder by another spelling joins that folder.
    sorting.move_sender(ctx, "w@tools.example", reads=True, folder="bills")
    assert mail.sender_sides(ctx)["Bills"] == {"z@tools.example": False, "w@tools.example": False}
    # Its own name in another case is a rename, not a clash.
    mail.update_category(UpdateCategory(name="Invoices", new_name="invoices"), ctx)
    assert folder(ctx, "INVOICES")["name"] == "invoices"


def test_renaming_changes_only_the_name(ctx: Context) -> None:  # noqa: F811
    mail.save_category(by_sender("Projects", "lead@work.example"), ctx)
    mail.save_category(
        by_sender("Alpha", "alpha@work.example").model_copy(update={"parent": "Projects"}), ctx
    )
    filed = stored(ctx, "Alpha", "alpha@work.example", "Here.")
    mail.update_category(UpdateCategory(name="Projects", new_name="Work"), ctx)
    assert folder(ctx, "Alpha")["parent"] == "Work"
    assert listed(ctx, "Work") == {filed.thread}
    assert thread_of(ctx, filed)["category"] == "Alpha"
    mail.update_category(UpdateCategory(name="Alpha", new_name="Bosch"), ctx)
    assert thread_of(ctx, filed)["category"] == "Bosch"
    (rule,) = [r for r in rules.load_rules(ctx.config.home) if r.actions.category == "Bosch"]
    assert rule.name == mail.CATEGORY_RULE_PREFIX + "Bosch"
    # What the rule marked on each email follows it, so nothing reads as filed by a lost rule.
    assert thread_of(ctx, filed)["latest_rule"] == rule.name
    later = stored(ctx, "Alpha again", "alpha@work.example", "Here.")
    assert thread_of(ctx, later)["category"] == "Bosch"


def test_moving_changes_only_the_parent_and_takes_its_new_side(ctx: Context) -> None:  # noqa: F811
    mail.save_category(by_sender("Projects", "lead@work.example"), ctx)
    mail.save_category(
        by_sender("Alpha", "alpha@work.example").model_copy(update={"parent": "Projects"}), ctx
    )
    mail.save_category(by_sender("Noise", "bot@tools.example", reads=False), ctx)
    sorting.move_sender(ctx, "ping@tools.example", reads=True, folder="Alpha")
    filed = stored(ctx, "Alpha", "alpha@work.example", "Here.")
    # Into a folder kept from the AI: the folder, everything in it and its senders go with it.
    mail.update_category(UpdateCategory(name="Projects", parent="Noise"), ctx)
    assert (folder(ctx, "Projects")["parent"], folder(ctx, "Projects")["ai_reads"]) == ("Noise", 0)
    assert folder(ctx, "Alpha")["ai_reads"] == 0
    assert thread_of(ctx, filed)["category"] == "Alpha"
    sides = mail.sender_sides(ctx)
    assert sides["Alpha"] == {"alpha@work.example": True, "ping@tools.example": True}
    assert stored(ctx, "Alpha later", "alpha@work.example", "Here.").skip_agent
    # Back to the top of the Inbox.
    mail.update_category(UpdateCategory(name="Projects", parent="", ai_reads=True), ctx)
    assert (folder(ctx, "Projects")["parent"], folder(ctx, "Alpha")["ai_reads"]) == (None, 1)
    assert not stored(ctx, "Alpha last", "alpha@work.example", "Here.").skip_agent
    # A folder can't go inside itself or one of its own.
    with pytest.raises(CommandError, match="inside itself"):
        mail.update_category(UpdateCategory(name="Projects", parent="Alpha"), ctx)
    # Inside another, a folder can't take a side of its own: it goes to the top of the other home.
    mail.update_category(UpdateCategory(name="Alpha", ai_reads=False), ctx)
    assert (folder(ctx, "Alpha")["parent"], folder(ctx, "Alpha")["ai_reads"]) == (None, 0)


def test_a_folder_kept_from_the_ai_is_filled_by_rules_only(ctx: Context) -> None:  # noqa: F811
    with pytest.raises(CommandError, match="filled by a rule"):
        mail.save_category(
            SaveCategory(name="Hidden", mode="smart", description="x", ai_reads=False), ctx
        )
    mail.save_category(SaveCategory(name="Trips", mode="smart", description="Travel plans"), ctx)
    mail.save_category(by_sender("Noise", "bot@tools.example", reads=False), ctx)
    with pytest.raises(CommandError, match="filled by a rule"):
        mail.save_category(
            SaveCategory(name="Inner", mode="smart", description="x", parent="Noise"), ctx
        )
    # The mail agent is offered only the smart folders on the AI's side.
    mail.update_category(UpdateCategory(name="Trips", ai_reads=False), ctx)
    offered = ctx.bus.db.fetch_all(
        "SELECT name FROM mail_categories WHERE proposed = 0 AND mode = 'smart' AND ai_reads = 1"
    )
    assert "Trips" not in {row["name"] for row in offered}


def test_a_rule_of_any_shape_files_what_matches_and_counts_it_first(ctx: Context) -> None:  # noqa: F811
    personal = stored(ctx, "Weekend", "kim@else.example", "This is personal, keep it.")
    stored(ctx, "Work", "kim@else.example", "About the project.")
    stored(ctx, "Other", "ann@new.example", "Something personal too.")
    conditions = [
        RuleCondition(field="body", value="personal"),
        RuleCondition(field="sender", value="kim@"),
    ]
    assert mail.preview_rule(ctx, conditions) == 1
    saved = mail.save_category(
        SaveCategory(name="Personal", mode="exact", conditions=conditions, in_priority=True), ctx
    )
    assert saved.filed == 1
    assert listed(ctx, "Personal") == {personal.thread}
    # In the Inbox, a rule files it and the AI still reads it; Show in Priority puts it there.
    later = stored(ctx, "Again", "kim@else.example", "Personal again.")
    assert not later.skip_agent and thread_of(ctx, later)["category"] == "Personal"
    assert later.thread not in in_view(ctx, "priority")
    update_settings(UpdateSettings(priority_shows=["folders"]), ctx)
    assert later.thread in in_view(ctx, "priority")
    # Saved without filing what's here, only new mail follows it.
    mail.save_category(
        SaveCategory(
            name="Projects",
            mode="exact",
            conditions=[RuleCondition(field="body", value="project")],
            file_existing=False,
        ),
        ctx,
    )
    assert listed(ctx, "Projects") == set()


def test_filing_keeps_mail_from_the_ai_first_and_one_folder_per_email(ctx: Context) -> None:  # noqa: F811
    rules.change_rules(
        ctx.config.home,
        lambda _: [
            MailRule(
                name="Read it",
                conditions=[RuleCondition(field="subject", value="report")],
                actions=RuleActions(category="Reports"),
            ),
            MailRule(
                name="Keep it",
                conditions=[RuleCondition(field="sender_exact", value="ci@tools.example")],
                actions=RuleActions(category="Tools", skip_agent=True),
            ),
        ],
    )
    result = stored(ctx, "Weekly report", "ci@tools.example")
    row = thread_of(ctx, result)
    assert result.skip_agent and row["category"] == "Tools"
    assert row["extra_categories"] == "[]"


def test_a_mixed_folder_splits_with_its_mail_and_rules_and_can_be_put_back(ctx: Context) -> None:  # noqa: F811
    sorting.move_sender(ctx, "orders@shop.example", reads=True, folder="Shopping")
    sorting.move_sender(ctx, "deals@shop.example", reads=False, folder="Shopping", strict=False)
    order = stored(ctx, "Your order", "orders@shop.example", "Shipped.")
    deal = stored(ctx, "50% off", "deals@shop.example", "Sale.")
    assert {thread_of(ctx, order)["category"], thread_of(ctx, deal)["category"]} == {"Shopping"}
    (mixed,) = mail.mixed_folders(None, ctx).folders  # type: ignore[arg-type]
    assert mixed.name == "Shopping" and [s.sender for s in mixed.kept_senders] == [
        "deals@shop.example"
    ]
    assert mixed.suggested == "Shopping offers"
    # The name it's given for the kept half has to be free.
    with pytest.raises(CommandError, match="already a folder"):
        mail.split_folders(
            SplitFolders(splits=[FolderSplit(name="Shopping", kept_name="shopping")]), ctx
        )
    mail.split_folders(
        SplitFolders(splits=[FolderSplit(name="Shopping", kept_name=mixed.suggested)]), ctx
    )
    assert thread_of(ctx, deal)["category"] == "Shopping offers"
    assert thread_of(ctx, order)["category"] == "Shopping"
    assert folder(ctx, "Shopping offers")["ai_reads"] == 0
    assert not mail.mixed_folders(None, ctx).folders  # type: ignore[arg-type]
    assert stored(ctx, "70% off", "deals@shop.example", "Sale.").skip_agent
    # Undo puts the kept half back.
    mail.split_folders(
        SplitFolders(splits=[FolderSplit(name="Shopping", kept_name="Shopping offers")], undo=True),
        ctx,
    )
    assert folders.find(ctx.bus.db, "Shopping offers") is None
    assert thread_of(ctx, deal)["category"] == "Shopping"
    assert len(mail.mixed_folders(None, ctx).folders) == 1  # type: ignore[arg-type]


def test_removing_a_folder_leaves_its_mail_and_folders_where_it_was(ctx: Context) -> None:  # noqa: F811
    mail.save_category(by_sender("Noise", "bot@tools.example", reads=False), ctx)
    mail.save_category(
        by_sender("Builds", "ci@tools.example", reads=False).model_copy(update={"parent": "Noise"}),
        ctx,
    )
    mail.save_category(
        by_sender("Nightly", "night@tools.example", reads=False).model_copy(
            update={"parent": "Builds"}
        ),
        ctx,
    )
    build = stored(ctx, "Build passed", "ci@tools.example")
    mail.remove_category(CategoryName(name="Builds"), ctx)
    assert folder(ctx, "Nightly")["parent"] == "Noise"
    assert thread_of(ctx, build)["category"] == "Noise"
    assert stored(ctx, "Build again", "ci@tools.example").skip_agent
    # At the top of Kept from the AI, its mail stays kept, in the catch-all.
    mail.remove_category(CategoryName(name="Noise"), ctx)
    assert thread_of(ctx, build)["category"] == "Automated"
    assert build.thread in in_view(ctx, "kept")
    with pytest.raises(CommandError):
        mail.remove_category(CategoryName(name="Automated"), ctx)


def test_folders_named_like_paths_become_a_tree_once(ctx: Context) -> None:  # noqa: F811
    with ctx.bus.db.transaction() as tx:
        for name, reads in [
            ("Automated", 0),
            ("Automated/linkedin", 0),
            ("Automated/beehiiv", 0),
            ("Projects", 1),
            ("Projects/Alpha", 1),
            ("linkedin", 1),
            ("AI & Tech", 1),
        ]:
            tx.execute(
                "INSERT INTO mail_categories (name, source, mode, description, ai_reads, created)"
                " VALUES (?, 'user', 'exact', ?, ?, '2026-11-01')",
                (name, name, reads),
            )
        tx.execute("DELETE FROM migrations WHERE id = ?", (mail.FOLDER_TREE_UPGRADE,))
    sorting.move_sender(ctx, "news@linkedin.example", reads=False, folder="Automated/linkedin")
    sorting.move_sender(ctx, "ai@tech.example", reads=False, folder="Automated", strict=False)
    rules.change_rules(
        ctx.config.home,
        lambda existing: [
            *existing,
            MailRule(
                name="Sorted: AI & Tech: ai@tech.example",
                conditions=[RuleCondition(field="sender_exact", value="ai2@tech.example")],
                actions=RuleActions(category="AI & Tech", skip_agent=True),
            ),
        ],
    )
    post = stored(ctx, "New connection", "news@linkedin.example")
    assert thread_of(ctx, post)["category"] == "Automated/linkedin"
    mail._folder_tree_upgrade(ctx)
    names = {row["name"] for row in ctx.bus.db.fetch_all("SELECT name FROM mail_categories")}
    assert not any("/" in name for name in names)
    # linkedin was taken on the other side, so the kept one gets the next free name.
    assert folder(ctx, "linkedin 2")["ai_reads"] == 0 and not folder(ctx, "linkedin 2")["parent"]
    assert thread_of(ctx, post)["category"] == "linkedin 2"
    assert folder(ctx, "beehiiv")["ai_reads"] == 0
    assert folder(ctx, "Alpha")["parent"] == "Projects"
    # Every rule of AI & Tech kept its mail from the AI, so it moves to Kept from the AI.
    assert folder(ctx, "AI & Tech")["ai_reads"] == 0
    assert stored(ctx, "Another", "news@linkedin.example").skip_agent
    # Only once.
    mail.update_category(UpdateCategory(name="AI & Tech", ai_reads=True), ctx)
    mail._folder_tree_upgrade(ctx)
    assert folder(ctx, "AI & Tech")["ai_reads"] == 1


def test_sorting_makes_plain_folders_on_one_side(ctx: Context) -> None:  # noqa: F811
    mail.save_category(by_sender("Builds", "lead@work.example"), ctx)
    for n in range(8):
        stored(ctx, f"Build {n} passed", "ci@tools.example")
    sorting.prepare(ctx)
    for _ in range(200):
        status = sorting.status(ctx)
        if status.state == "ready":
            break
        import time

        time.sleep(0.02)
    from nexusai.contracts.mail import ApplyMailSort, SortSenderChoice

    sorting.apply(
        ctx,
        ApplyMailSort(
            senders=[
                SortSenderChoice(sender="ci@tools.example", side="ignores", own=True, name="Builds")
            ]
        ),
    )
    # The AI's side already has Builds, so the kept folder gets a name of its own.
    kept = [
        row["name"]
        for row in ctx.bus.db.fetch_all(
            "SELECT name FROM mail_categories WHERE ai_reads = 0 AND name != 'Automated'"
        )
    ]
    assert kept == ["Builds updates"]
    assert folder(ctx, "Builds")["ai_reads"] == 1


def test_a_mailbox_sorted_before_sorting_was_saved_counts_as_sorted(ctx: Context) -> None:  # noqa: F811
    # Older tools wrote "the sender has" rather than "it's from".
    rules.change_rules(
        ctx.config.home,
        lambda _: [
            MailRule(
                name="linkedin: news@linkedin.example",
                conditions=[RuleCondition(field="sender", value="news@linkedin.example")],
                actions=RuleActions(category="linkedin", skip_agent=True),
            )
        ],
    )
    # Learning hasn't started: recording it now could start it, so it waits.
    assert not sorting.record_past_sorting(ctx)
    with ctx.bus.db.transaction() as tx:
        tx.execute("INSERT INTO agent_defaults (key, value) VALUES ('mail_learning', 'asking')")
    assert sorting.record_past_sorting(ctx)
    assert sorting.decided(ctx) == "done"
    assert not sorting.record_past_sorting(ctx)


def test_unread_counts_in_one_pass_match_counting_each_folder(ctx: Context) -> None:  # noqa: F811
    """The sidebar's unread counts are worked out in one pass now (2026-11-29, for speed); each
    must be what counting that folder alone gives."""
    for index in range(6):
        stored(ctx, f"Note {index}", f"person{index}@example.com")
    db = ctx.bus.db
    account = db.fetch_all("SELECT account FROM threads LIMIT 1")[0]["account"]
    # Some read, some flagged, so the filters differ.
    with db.transaction() as tx:
        tx.execute("UPDATE threads SET unread_count = 0 WHERE id % 3 = 0")
        tx.execute("UPDATE threads SET flagged = 1 WHERE id % 2 = 0")
    one_pass = store.unread_counts(db, account)
    for name, where in store.FOLDER_FILTERS.items():
        alone = db.fetch_all(
            f"SELECT COUNT(*) AS n FROM threads WHERE account = ? AND unread_count > 0 AND {where}",  # noqa: S608
            (account,),
        )[0]["n"]
        assert one_pass[name] == alone, name
    assert any(one_pass.values())


def test_a_kept_private_folder_page_lists_its_mail(ctx: Context) -> None:  # noqa: F811
    # Bug 2026-12-09: a folder page asked for "reads", which leaves out every Kept private folder,
    # so its count showed mail and its page was empty. A folder page asks for "inbox".
    mail.save_category(by_sender("Noise", "bot@tools.example", reads=False), ctx)
    kept = stored(ctx, "Build 12", "bot@tools.example")
    page = store.list_threads(ctx.bus.db, "test", "inbox", "Noise", None, 100)
    assert {row.id for row in page.threads} == {kept.thread} and page.total == 1
    assert store.list_threads(ctx.bus.db, "test", "reads", "Noise", None, 100).total == 0


def test_a_saved_rule_moves_the_mail_already_here(ctx: Context) -> None:  # noqa: F811
    # Bug 2026-12-09: saving a rule only changed new mail, so what matched stayed where it was.
    old = stored(ctx, "[PLM] build 4.2 review", "priya@corp.example")
    other = stored(ctx, "Lunch", "priya@corp.example")
    plm = MailRule(
        name="PLM mail",
        conditions=[RuleCondition(field="subject_prefix", value="[PLM]")],
        actions=RuleActions(category="PLM"),
    )
    mail.save_rules(RuleSet(rules=[*rules.load_rules(ctx.config.home), plm]), ctx)
    assert thread_of(ctx, old)["category"] == "PLM"
    assert thread_of(ctx, other)["category"] != "PLM"
    # Posty's door does the same.
    later = stored(ctx, "[JIRA] NEX-1", "jira@tools.example")
    jira = MailRule(
        name="Jira mail",
        conditions=[RuleCondition(field="subject_prefix", value="[JIRA]")],
        actions=RuleActions(category="Jira"),
    )
    mail.upsert_rule(ctx, jira)
    assert thread_of(ctx, later)["category"] == "Jira"


def test_a_rule_files_into_a_real_folder_on_its_side_with_one_name(ctx: Context) -> None:  # noqa: F811
    # Bug 2026-12-09: a rule naming a new folder made none (it showed on the Read side), and "plm"
    # beside PLM made a second folder.
    mail.save_category(SaveCategory(name="PLM", mode="smart", description="PLM"), ctx)
    hide = MailRule(
        name="Hide news",
        conditions=[RuleCondition(field="sender", value="news@letters.example")],
        actions=RuleActions(category="News", skip_agent=True),
    )
    lower = MailRule(
        name="plm by tag",
        conditions=[RuleCondition(field="tag", value="PLM")],
        actions=RuleActions(category="plm"),
    )
    mail.save_rules(RuleSet(rules=[*rules.load_rules(ctx.config.home), hide, lower]), ctx)
    news = folder(ctx, "News")
    assert news["name"] == "News" and not news["ai_reads"]
    saved = {rule.name: rule for rule in rules.load_rules(ctx.config.home)}
    assert saved["plm by tag"].actions.category == "PLM"
    assert len([row for row in ctx.bus.db.fetch_all(
        "SELECT name FROM mail_categories WHERE name = 'plm' COLLATE NOCASE")]) == 1  # fmt: skip
    # A rule can't take a home's name.
    with pytest.raises(CommandError):
        mail.save_rules(RuleSet(rules=[hide.model_copy(update={
            "name": "x", "actions": RuleActions(category="Kept private")})]), ctx)  # fmt: skip


def test_moving_a_conversation_files_into_one_real_folder(ctx: Context) -> None:  # noqa: F811
    mail.save_category(SaveCategory(name="PLM", mode="smart", description="PLM"), ctx)
    one = stored(ctx, "Hello", "kim@else.example")
    mail.set_category(SetThreadCategory(id=one.thread, category="plm"), ctx)
    assert thread_of(ctx, one)["category"] == "PLM"
    # A new name makes a real folder, on the Read side, not a name only this mail has.
    mail.set_category(SetThreadCategory(id=one.thread, category="Finance"), ctx)
    assert folder(ctx, "Finance")["ai_reads"]
    with pytest.raises(CommandError):
        mail.set_category(SetThreadCategory(id=one.thread, category="Priority"), ctx)
    mail.set_category(SetThreadCategory(id=one.thread, category=None), ctx)
    assert thread_of(ctx, one)["category"] is None


def test_merging_into_a_new_name_keeps_kept_mail_kept(ctx: Context) -> None:  # noqa: F811
    # Bug 2026-12-09: the new folder was made on the Read side, so kept mail reached the AI, and
    # the old folder's own rule kept the old name.
    mail.save_category(by_sender("Bots", "bot@tools.example", reads=False), ctx)
    mail.save_category(by_sender("Alerts", "alert@tools.example", reads=False), ctx)
    bot = stored(ctx, "Build 12", "bot@tools.example")
    mail.merge_categories(MergeCategories(names=["Bots", "Alerts"], into="Machines"), ctx)
    machines = folder(ctx, "Machines")
    assert not machines["ai_reads"]
    assert thread_of(ctx, bot)["category"] == "Machines"
    assert folders.find(ctx.bus.db, "Bots") is None
    saved = rules.load_rules(ctx.config.home)
    assert all(not r.name.startswith("Category: Bots") for r in saved)
    assert all(r.actions.skip_agent for r in saved if r.actions.category == "Machines")
    # New mail from a merged sender still lands in the new folder, kept.
    later = stored(ctx, "Build 13", "bot@tools.example")
    assert later.skip_agent and thread_of(ctx, later)["category"] == "Machines"


def test_changing_a_folders_sender_moves_its_mail(ctx: Context) -> None:  # noqa: F811
    # Bug 2026-12-09: the new sender filed only new mail.
    mail.save_category(by_sender("Builds", "ci@tools.example"), ctx)
    old = stored(ctx, "Deploy 7", "deploy@tools.example")
    mail.update_category(UpdateCategory(name="Builds", sender="deploy@tools.example"), ctx)
    assert thread_of(ctx, old)["category"] == "Builds"


def test_filing_older_mail_keeps_a_rule_of_several_lines(ctx: Context) -> None:  # noqa: F811
    # Bug 2026-12-09: it rebuilt the rule from one sender or subject, losing the rest.
    conditions = [
        RuleCondition(field="subject_prefix", value="[PLM]"),
        RuleCondition(field="sender", value="plm@"),
    ]
    mail.save_category(
        SaveCategory(name="PLM", mode="exact", conditions=conditions, file_existing=False), ctx
    )
    old = stored(ctx, "[PLM] ECO-9", "plm@corp.example")
    mail.update_category(UpdateCategory(name="PLM", in_priority=False), ctx)
    with ctx.bus.db.transaction() as tx:
        tx.execute("UPDATE threads SET category = NULL WHERE id = ?", (old.thread,))
    mail.sort_category(SortCategory(name="PLM", confirm=True), ctx)
    assert thread_of(ctx, old)["category"] == "PLM"
    own = [r for r in rules.load_rules(ctx.config.home) if r.name == "Category: PLM"]
    assert len(own) == 1 and len(own[0].conditions) == 2


def test_a_folder_an_old_rule_made_shows_on_its_mails_side(ctx: Context) -> None:  # noqa: F811
    # Bug 2026-12-09: a folder only a rule named was always listed on the Read side.
    old = MailRule(
        name="Old hide",
        conditions=[RuleCondition(field="sender", value="news@letters.example")],
        actions=RuleActions(category="Letters", skip_agent=True),
    )
    rules.save_rules(ctx.config.home, RuleSet(rules=[*rules.load_rules(ctx.config.home), old]))
    stored(ctx, "Issue 4", "news@letters.example")
    listed_rows = {row.name: row for row in mail.category_rows(ctx)}
    assert listed_rows["Letters"].ai_reads is False


def test_a_rule_with_several_values_on_a_line_moves_all_they_catch(ctx: Context) -> None:  # noqa: F811
    news = stored(ctx, "Newsletter 12", "a@letters.example")
    digest = stored(ctx, "Digest: week 4", "b@letters.example")
    other = stored(ctx, "Lunch", "a@letters.example")
    rule = MailRule(
        name="Letters",
        conditions=[RuleCondition(field="subject_prefix", value="Newsletter", values=["Digest"])],
        actions=RuleActions(category="Letters", skip_agent=True),
    )
    mail.save_rules(RuleSet(rules=[*rules.load_rules(ctx.config.home), rule]), ctx)
    assert thread_of(ctx, news)["category"] == "Letters"
    assert thread_of(ctx, digest)["category"] == "Letters"
    assert thread_of(ctx, other)["category"] != "Letters"
    assert not folder(ctx, "Letters")["ai_reads"]


def test_a_rules_preview_counts_what_saving_it_would_move(ctx: Context) -> None:  # noqa: F811
    mail.save_category(SaveCategory(name="PLM", mode="smart", description="PLM"), ctx)
    here = stored(ctx, "[PLM] ECO-1", "plm@corp.example")
    stored(ctx, "[PLM] ECO-2", "plm@corp.example")
    mail.set_category(SetThreadCategory(id=here.thread, category="PLM"), ctx)
    rule = MailRule(
        name="PLM",
        conditions=[RuleCondition(field="subject_prefix", value="[PLM]")],
        actions=RuleActions(category="plm"),
    )
    seen = mail.preview_whole_rule(PreviewRule(rule=rule), ctx)
    assert (seen.conversations, seen.to_move) == (2, 1)


def test_view_lists_what_would_move_and_what_is_already_there(ctx: Context) -> None:  # noqa: F811
    mail.save_category(SaveCategory(name="PLM", mode="smart", description="PLM"), ctx)
    here = stored(ctx, "[PLM] ECO-1", "plm@corp.example")
    moving = stored(ctx, "[PLM] ECO-2", "plm@corp.example")
    mail.set_category(SetThreadCategory(id=here.thread, category="PLM"), ctx)
    rule = MailRule(
        name="PLM",
        conditions=[RuleCondition(field="subject_prefix", value="[PLM]")],
        actions=RuleActions(category="PLM"),
    )
    listed_ = mail.rule_matches_listed(PreviewRule(rule=rule), ctx)
    assert [e.thread for e in listed_.to_move] == [moving.thread]
    assert [e.thread for e in listed_.here] == [here.thread]
    assert listed_.named == []


def test_a_new_folders_unless_lines_keep_mail_out(ctx: Context) -> None:  # noqa: F811
    news = stored(ctx, "Newsletter 12", "a@letters.example")
    bill = stored(ctx, "Newsletter invoice", "a@letters.example")
    mail.save_category(
        SaveCategory(
            name="Letters",
            mode="exact",
            ai_reads=False,
            conditions=[RuleCondition(field="subject_prefix", value="Newsletter")],
            exceptions=[RuleCondition(field="subject", value="invoice", values=["receipt"])],
        ),
        ctx,
    )
    assert thread_of(ctx, news)["category"] == "Letters"
    assert thread_of(ctx, bill)["category"] != "Letters"
    own = [r for r in rules.load_rules(ctx.config.home) if r.name == "Category: Letters"]
    assert own[0].exceptions[0].values == ["receipt"]


def test_editing_a_folders_rule_lines_moves_its_mail(ctx: Context) -> None:  # noqa: F811
    old = stored(ctx, "[PLM] ECO-1", "plm@corp.example")
    swarm = stored(ctx, "Swarm: change 1", "swarm@corp.example")
    note = stored(ctx, "Swarm: release note", "swarm@corp.example")
    mail.save_category(
        SaveCategory(
            name="PLM",
            mode="exact",
            ai_reads=False,
            conditions=[RuleCondition(field="subject_prefix", value="[PLM]")],
        ),
        ctx,
    )
    mail.update_category(
        UpdateCategory(
            name="PLM",
            new_name="Reviews",
            conditions=[RuleCondition(field="subject_prefix", value="[PLM]", values=["Swarm:"])],
            exceptions=[RuleCondition(field="subject", value="release note")],
        ),
        ctx,
    )
    assert thread_of(ctx, old)["category"] == "Reviews"
    assert thread_of(ctx, swarm)["category"] == "Reviews"
    assert thread_of(ctx, note)["category"] != "Reviews"
    own = [r for r in rules.load_rules(ctx.config.home) if r.actions.category == "Reviews"]
    assert [r.name for r in own] == ["Category: Reviews"]
    assert own[0].conditions[0].values == ["Swarm:"] and own[0].actions.skip_agent


def test_editing_with_no_rule_lines_is_refused(ctx: Context) -> None:  # noqa: F811
    mail.save_category(SaveCategory(name="PLM", mode="smart", description="PLM"), ctx)
    with pytest.raises(CommandError):
        mail.update_category(
            UpdateCategory(name="PLM", conditions=[RuleCondition(field="subject", value=" ")]), ctx
        )


def test_a_preview_counts_only_what_saving_really_moves(ctx: Context) -> None:  # noqa: F811
    # Bug 2026-12-10: the dialog said 3 would move into a new Read folder, and none did: a rule
    # keeping that sender's mail from the AI is asked first, so saving rightly left them.
    kept_rule = MailRule(
        name="Sorted: Automated: swarm-noreply@corp.example · change swarm",
        conditions=[
            RuleCondition(field="sender_exact", value="swarm-noreply@corp.example"),
            RuleCondition(field="subject_words", value="change swarm"),
        ],
        actions=RuleActions(category="Automated", skip_agent=True),
    )
    mail.save_rules(RuleSet(rules=[*rules.load_rules(ctx.config.home), kept_rule]), ctx)
    kept = stored(ctx, "Swarm: Wei commented on change 88213", "swarm-noreply@corp.example")
    free = stored(ctx, "Swarm: release notes", "notes@corp.example")
    rule = MailRule(
        name="preview",
        conditions=[RuleCondition(field="subject_prefix", value="Swarm:")],
        actions=RuleActions(category="Swarm reviews"),
    )
    seen = mail.preview_whole_rule(PreviewRule(rule=rule), ctx)
    listed_ = mail.rule_matches_listed(PreviewRule(rule=rule), ctx)
    assert (seen.conversations, seen.to_move) == (2, 1)
    assert [e.thread for e in listed_.to_move] == [free.thread]
    assert [e.thread for e in listed_.here] == [kept.thread]
    saved = mail.save_category(
        SaveCategory(
            name="Swarm reviews",
            mode="exact",
            ai_reads=True,
            conditions=[RuleCondition(field="subject_prefix", value="Swarm:")],
        ),
        ctx,
    )
    assert saved.filed == seen.to_move
    assert thread_of(ctx, kept)["category"] == "Automated"


def test_a_preview_counts_mail_another_rule_of_the_same_folder_moves(ctx: Context) -> None:  # noqa: F811
    # Saving moves mail whichever of the folder's rules wins; the preview counted only its own.
    with_rule = SaveCategory(
        name="Swarm reviews",
        mode="exact",
        ai_reads=True,
        conditions=[RuleCondition(field="subject_prefix", value="Swarm:")],
    )
    mail.save_category(with_rule, ctx)
    sender_rule = MailRule(
        name="Sorted: Swarm reviews: swarm-noreply@corp.example",
        conditions=[RuleCondition(field="sender_exact", value="swarm-noreply@corp.example")],
        actions=RuleActions(category="Swarm reviews", skip_agent=True),
    )
    mail.save_rules(RuleSet(rules=[*rules.load_rules(ctx.config.home), sender_rule]), ctx)
    elsewhere = stored_by(ctx, "Swarm: Wei commented on change 88213", "swarm-noreply@corp.example")
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "UPDATE threads SET category='Automated', category_source='rule' WHERE id=?",
            (elsewhere.thread,),
        )
    rule = MailRule(
        name="preview",
        conditions=with_rule.conditions,
        actions=RuleActions(category="Swarm reviews"),
    )
    seen = mail.preview_whole_rule(PreviewRule(rule=rule), ctx)
    saved = mail.save_category(with_rule, ctx)
    assert saved.filed == seen.to_move == 1
    assert thread_of(ctx, elsewhere)["category"] == "Swarm reviews"


def test_saving_counts_only_mail_that_changes_folder(ctx: Context) -> None:  # noqa: F811
    # Bug 2026-12-10: saving said "filed 2" when one of them was in the folder already.
    sender_rule = MailRule(
        name="Sorted: Swarm reviews: swarm-noreply@corp.example",
        conditions=[RuleCondition(field="sender_exact", value="swarm-noreply@corp.example")],
        actions=RuleActions(category="Swarm reviews", skip_agent=True),
    )
    mail.save_rules(RuleSet(rules=[*rules.load_rules(ctx.config.home), sender_rule]), ctx)
    there = stored(ctx, "Swarm: Wei commented on change 88213", "swarm-noreply@corp.example")
    stored(ctx, "Swarm: release notes", "notes@corp.example")
    assert thread_of(ctx, there)["category"] == "Swarm reviews"
    conditions = [RuleCondition(field="subject_prefix", value="Swarm:")]
    rule = MailRule(
        name="preview", conditions=conditions, actions=RuleActions(category="Swarm reviews")
    )
    seen = mail.preview_whole_rule(PreviewRule(rule=rule), ctx)
    saved = mail.save_category(
        SaveCategory(name="Swarm reviews", mode="exact", ai_reads=True, conditions=conditions), ctx
    )
    assert saved.filed == seen.to_move == 1

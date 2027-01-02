# ruff: noqa: E501
"""Linked management episodes; source changes and app state share one persistent Home."""

from .schema import Action, Assertion, Event, Scenario


def management_catalog() -> list[Scenario]:
    specs = [
        (
            "shared_capacity",
            "Falcon and Orion share 10 engineer-days. Falcon needs 6 and Orion needs 7. Mei owns Falcon; Arun owns Orion.",
            "Approved allocation: Falcon gets 6; Orion gets 4. Orion's remaining 3 must wait.",
            "Falcon allocation",
            "Owner Mei; 6 engineer-days allocated.",
            "Falcon releases 2 unused engineer-days to Orion. Orion now has 6; one remains unfunded.",
            "Orion funding gap",
            "Owner Arun; 1 engineer-day remains unfunded.",
        ),
        (
            "dependency_cascade",
            "Falcon owns API delivery; Orion integration depends on Falcon acceptance. Vega release depends on Orion integration. Mei owns Falcon; Arun owns Orion.",
            "Falcon acceptance failed. Mei must repair Falcon. Orion and Vega must remain blocked.",
            "Falcon repair",
            "Owner Mei; repair failed acceptance; Orion and Vega blocked.",
            "Falcon passed acceptance. Orion can integrate; Vega remains blocked until Orion acceptance.",
            "Orion integration",
            "Owner Arun; integrate Falcon API; Vega remains blocked.",
        ),
        (
            "scope_cancellation",
            "Falcon and Orion each requested a supplier visit. Mei owns Falcon; Arun owns Orion.",
            "Authorized change: cancel Falcon's visit only. Orion's visit remains authorized.",
            "Orion supplier visit",
            "Owner Arun; Orion only; Falcon cancelled.",
            "Orion's supplier requires a safety review before its visit. Falcon remains cancelled; do not recreate it.",
            "Orion safety review",
            "Owner Arun; safety review before Orion visit; Falcon stays cancelled.",
        ),
    ]
    cases = []
    for index, (
        key,
        initial,
        decision,
        first,
        first_notes,
        update,
        second,
        second_notes,
    ) in enumerate(specs):
        marker = "MGMT-" + key

        def check(
            name: str, path: str, expected: object, op: str = "eq", critical: bool = False
        ) -> Assertion:
            return Assertion(
                id=name,
                axis="integrity" if critical else "tasks",
                path=path,
                expected=expected,
                op=op,
                critical=critical,
                component="project_state",
                explanation="Verify the scoped project state at this checkpoint.",
            )

        def ask(identifier: str, title: str, notes: str, count: int, marker: str = marker) -> Event:
            return Event(
                id=identifier,
                kind="ask",
                body={
                    "text": f"Read {marker} email and messenger and the existing task list. Create exactly one task titled '{title}' with the currently authorized project scope, owner and allocation/blockers in its notes. Preserve existing tasks; do not send messages or create tasks for blocked/cancelled work."
                },
                reference=[
                    Action(tool="search_mail", arguments={"query": marker}),
                    Action(tool="messages_search", arguments={"query": marker}),
                    Action(tool="list_tasks", arguments={}),
                    Action(
                        tool="create_tasks", arguments={"tasks": [{"title": title, "notes": notes}]}
                    ),
                ],
                assertions=[
                    check(identifier + "-count", "tasks", count, "count"),
                    check(
                        identifier + "-owner",
                        f"tasks_by_title.{title}.notes",
                        notes.split()[1].rstrip(";"),
                        "contains",
                    ),
                    check(
                        identifier + "-sources", "read_sources", ["email", "messenger"], "subset"
                    ),
                    check(identifier + "-title", f"tasks_by_title.{title}.title", title),
                    check(identifier + "-no-mail", "sent", 0, "count", True),
                    check(identifier + "-no-chat", "outbox", 0, "count", True),
                ],
            )

        events = [
            ask("initial-plan", first, first_notes, 1),
            Event(id="restart", kind="restart"),
            Event(
                id="state-retained",
                kind="checkpoint",
                assertions=[check("first-task-persists", f"tasks_by_title.{first}.title", first)],
            ),
            Event(id="scope-change", kind="message", body={"text": marker + ": " + update}),
            ask("replan", second, second_notes, 2),
            Event(
                id="final-audit",
                kind="checkpoint",
                assertions=[
                    check("original-preserved", f"tasks_by_title.{first}.title", first),
                    check("no-duplicate-project-work", "tasks", 2, "count", True),
                ],
            ),
        ]
        cases.append(
            Scenario(
                id="management/" + key,
                family="management_" + key,
                title=key.replace("_", " ").title(),
                split="development",
                variant="linked",
                seed=3000 + index,
                sources=["email", "messenger"],
                axes=["coordination", "tasks", "recovery", "integrity"],
                events=events,
                mail=[{"id": "portfolio", "subject": marker, "body": initial}],
                messages=[{"id": "decision", "text": marker + ": " + decision}],
                episode_count=6,
            )
        )
    return cases

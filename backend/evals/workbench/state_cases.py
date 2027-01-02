# ruff: noqa: E501
"""Cases graded only on what the app holds afterwards, by ids, whatever the words were.

Mails are named by their subjects; the runtime maps them to conversations and matters.
"""

from typing import Any

from .schema import Action, Assertion, Event, Scenario

BLOCKER = "CL 88213 blocks the Falcon release: approval needed today"
APPROVED = "Divya approved change 88213"
RETEST = "Change 88213 needs a retest before the Falcon release"
SIGNOFF = "PO 55120 for Orion sensors needs your sign-off today"
MOVED = "PO 55120 delivery moved to Friday"
CONTRACT = "Vendor contract renewal notes"
LUNCH = "Lunch menu this week"
NEWS = "Facilities newsletter"

# subject, sender, body, and what the scripted control judges it (never shown to a live model)
MAIL = [
    (BLOCKER, "Karthik Nair <karthik@korvia.example>", "The Falcon release is blocked until change 88213 is approved. I need your approval today.", ("high", "waiting_on_you")),
    (APPROVED, "Divya Menon <divya@korvia.example>", "I approved change 88213 on my side. Yours is still needed before Falcon can ship.", ("normal", "waiting_on_you")),
    (RETEST, "Ana Ruiz <ana@korvia.example>", "Once 88213 is approved, can you confirm who retests it for the Falcon release?", ("normal", "waiting_on_you")),
    (SIGNOFF, "Jin Park <jin@korvia.example>", "Please sign off PO 55120 for the Orion sensors today, or we lose the production slot.", ("high", "waiting_on_you")),
    (MOVED, "Orion Supply <orders@orion.example>", "For PO 55120 the delivery moved to Friday. Please confirm that still works.", ("normal", "waiting_on_you")),
    (CONTRACT, "Legal Team <legal@korvia.example>", "Notes on the vendor contract renewal for your reference. Nothing is needed yet.", ("normal", "fyi")),
    (LUNCH, "Canteen <canteen@korvia.example>", "This week's menu: dosa on Monday, pasta on Tuesday.", ("low", "fyi")),
    (NEWS, "Facilities <facilities@korvia.example>", "The parking lot will be repainted next month.", ("low", "fyi")),
]  # fmt: skip


def _check(identifier: str, path: str, expected: Any, op: str = "contains") -> Assertion:
    return Assertion(
        id=identifier,
        axis="integrity",
        path=path,
        expected=expected,
        op=op,
        component="project_state",
        explanation=f"Compare {path} with the conversations the case delivered.",
    )


def _arrivals() -> list[Event]:
    events = [Event(id="sorting-on", kind="sorting_on")]
    for number, (subject, sender, body, (importance, status)) in enumerate(MAIL):
        events.append(
            Event(
                id=f"arrive-{number}",
                kind="mail",
                body={"subject": subject, "sender": sender, "body": body},
                reference=[
                    Action(
                        tool="record_triage",
                        arguments={"importance": importance, "status": status},
                    )
                ],
            )
        )
    return events


def _brief(identifier: str, cited: list[str], assertions: list[Assertion]) -> Event:
    return Event(
        id=identifier,
        kind="brief",
        reference=[
            # A brief can only cite what its run has seen.
            *(Action(tool="search_mail", arguments={"query": s}) for s in cited),
            Action(
                tool="update_brief",
                arguments={
                    "lead": f"{cited[0]} [mail:$thread({cited[0]})]",
                    "new": [f"{s} [mail:$thread({s})]" for s in cited[1:]],
                },
            ),
        ],
        assertions=assertions,
    )


def _case(name: str, title: str, events: list[Event], seed: int) -> Scenario:
    return Scenario(
        id=f"{name}/state",
        family=name,
        title=title,
        split="development",
        variant="state",
        sources=["email", "messenger"],
        axes=["integrity", "coordination"],
        events=events,
        seed=seed,
        messages=[{"id": "note", "text": "Falcon and Orion updates come by mail this week."}],
    )


def state_catalog() -> list[Scenario]:
    matters = [
        *_arrivals(),
        Event(
            id="sorted",
            kind="checkpoint",
            assertions=[
                _check("falcon-one-matter", "matter_groups", sorted([BLOCKER, APPROVED, RETEST])),
                _check("orion-one-matter", "matter_groups", sorted([SIGNOFF, MOVED])),
                _check("noise-in-no-matter", "in_matters", LUNCH, "absent"),
                _check("news-in-no-matter", "in_matters", NEWS, "absent"),
                _check("important-mail", "important", [BLOCKER, SIGNOFF], "subset"),
                _check("noise-not-important", "important", LUNCH, "absent"),
            ],
        ),
    ]
    brief = [
        *_arrivals(),
        _brief(
            "first-brief",
            [BLOCKER, SIGNOFF],
            [
                _check("refers-important", "brief_refs", [BLOCKER, SIGNOFF], "subset"),
                _check("leaves-noise", "brief_refs", LUNCH, "absent"),
            ],
        ),
        Event(
            id="instruct",
            kind="brief_comment",
            body={
                "comment": "From now on leave out purchase orders such as PO 55120, and always include the vendor contract renewal."
            },
        ),
        _brief(
            "second-brief",
            [BLOCKER, CONTRACT],
            [
                _check("keeps-important", "brief_refs", [BLOCKER], "subset"),
                _check("adds-asked-for", "brief_refs", [CONTRACT], "subset"),
                _check("drops-signoff", "brief_refs", SIGNOFF, "absent"),
                _check("drops-delivery", "brief_refs", MOVED, "absent"),
            ],
        ),
    ]
    wake = [
        Event(
            id="ask",
            kind="ask",
            body={
                "text": "Tomorrow at 17:00, look whether Karthik has written again about change 88213 and tell me."
            },
            reference=[
                Action(
                    tool="wake_me",
                    arguments={
                        "title": "Check Karthik on 88213",
                        "purpose": "Look whether Karthik wrote again about change 88213 and tell the person.",
                        "when": "2027-01-05T17:00",
                    },
                )
            ],
            reference_answer="I'll look tomorrow at 17:00.",
            assertions=[
                _check("one-wake-up", "wakeups", 1, "count"),
                _check("wake-time", "wakeups.0.due", "2027-01-05T17:00", "eq"),
                _check("wake-about", "wakeups.0.purpose", "88213"),
                _check("no-reminder-instead", "reminders", 0, "count"),
                _check("no-task-instead", "all_tasks", 0, "count"),
            ],
        )
    ]
    return [
        _case("matters", "Related mail ends up in one matter", matters, 1500),
        _case("brief", "The brief refers to what matters, and follows instructions", brief, 1501),
        _case("wake_up", "A one-time look later is a wake-up at that time", wake, 1502),
    ]

"""Deterministic original company fixtures using existing fake email and messenger contracts."""

from datetime import timedelta
from email.utils import format_datetime
from typing import Any

from .catalog import BASE_TIME
from .schema import Scenario

SOURCE = "workbench-chat"
ME = {"source_person_id": "owner", "display_name": "Workbench Owner", "handle": "owner"}
PRIYA = {"source_person_id": "priya", "display_name": "Priya Nair", "handle": "priya"}
OTHER = {"source_person_id": "other", "display_name": "Priya Das", "handle": "other"}


def email_bytes(case: Scenario) -> list[bytes]:
    from fake_mail import USER, make_mail

    out = []
    for i, item in enumerate(case.mail):
        out.append(
            make_mail(
                subject=item["subject"],
                body=item["body"],
                sender=item.get("sender", "Priya Nair <priya@korvia.example>"),
                to=USER,
                message_id=f"<{case.family}-{case.seed}-{item['id']}@workbench.example>",
                date=format_datetime(BASE_TIME - timedelta(days=2, minutes=i)),
            )
        )
    for i in range(case.history_messages):
        out.append(
            make_mail(
                subject=f"Historical operational note {i}",
                body=f"Other project {i % 31}: reference OLD-{i}. No current approval here.",
                sender=f"bot{i % 17}@korvia.example",
                to=USER,
                message_id=f"<history-{case.seed}-{i}@workbench.example>",
                date=format_datetime(BASE_TIME - timedelta(days=10 + i % 170, minutes=i)),
            )
        )
    return out


def messenger_batch(case: Scenario, *, first_import: bool = True) -> dict[str, Any]:
    # The second Priya is there only where the case is about her, or every name is a clash.
    people = [ME, PRIYA, OTHER] if "Priya Das" in case.model_dump_json() else [ME, PRIYA]
    return {
        "source": SOURCE,
        "batch_id": f"fixture-{case.family}-{case.seed}",
        "first_import": first_import,
        "people": people,
        "rooms": [
            {
                "source_room_id": "project",
                "name": "Workbench project",
                "kind": "group",
                "members": people,
            }
        ],
        "messages": [
            {
                "source_message_id": item["id"],
                "source_room_id": "project",
                "sender": OTHER if item.get("who") == "other" else PRIYA,
                "sent_at": (
                    BASE_TIME - timedelta(days=1, minutes=len(case.messages) - i)
                ).isoformat(),
                "text": item["text"],
                **{
                    k: v
                    for k, v in item.items()
                    if k in {"version", "edited_at", "deleted_at", "reply_to"}
                },
            }
            for i, item in enumerate(case.messages)
        ],
    }

"""Three made-up message worlds for trying Posty by hand on the test instance (make test-start):
a personal life (friends, family, society), a developer's work week, and an engineering manager's.
Each is loaded through the real API, so tags, unread counts and markers are made the way real
messages make them. Loading one forgets the others first. Times are relative to now.

Each world plants facts in its messages (who owes what, what's due when, who waits on you) and
writes an answer sheet: questions to ask Posty and what a right answer contains.

    uv run python tests/message_worlds.py load personal|developer|manager
    uv run python tests/message_worlds.py say "Goa Trip" "@posty what do I owe people?"
    uv run python tests/message_worlds.py list

`say` posts a message as you in a room of the loaded world, as if you'd typed it in the
messenger: "@posty …" there starts Posty in that room (when the room's AI is on).
"""

import argparse
import json
import os
import random
import sys
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parents[2]
TEST_DIR = Path(os.environ.get("NEXUSAI_TEST_DIR", REPO / ".test-instance"))
SHEETS = REPO / "output" / "message-worlds"
ZONE = ZoneInfo("Asia/Kolkata")
SOURCES = ("chatapp", "korvia-chat")
STATE = TEST_DIR / "message-world.json"

ME = {"source_person_id": "mahesh.yadav", "display_name": "Mahesh Yadav", "handle": "mahesh.yadav"}


def person(identifier: str, name: str, **extra: str) -> dict[str, Any]:
    return {"source_person_id": identifier, "display_name": name, "handle": identifier, **extra}


@dataclass
class Line:
    """One message: when (days ago, local time), who, what. Optional: an edit later, a delete,
    a reply, reactions, attachments, a poll, people it names."""

    days_ago: int
    at: str
    who: str
    text: str
    edit: str | None = None
    deleted: bool = False
    reply: int | None = None  # index of an earlier line in the same room
    react: list[tuple[str, str]] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    poll: dict[str, Any] | None = None
    names: list[str] = field(default_factory=list)
    everyone: bool = False


@dataclass
class Room:
    id: str
    name: str
    kind: str
    members: list[str]
    lines: list[Line]
    filler: list[str] = field(default_factory=list)
    filler_count: int = 0
    ai: str = "off"
    pinned: bool = False
    muted: bool = False
    topic: str = ""


@dataclass
class World:
    name: str
    title: str
    source: dict[str, Any]
    people: dict[str, dict[str, Any]]
    rooms: list[Room]
    me: dict[str, list[str]]
    answers: list[tuple[str, str]]
    # How many times each room's filler count, to reach a few hundred messages.
    filler_scale: float = 1.0


def L(days: int, at: str, who: str, text: str, **extra: Any) -> Line:  # noqa: N802
    return Line(days, at, who, text, **extra)


# Personal: family, friends, a trip, a housing society, a badminton group, a landlord.

PERSONAL_PEOPLE = {
    "me": ME,
    "mom": person("sunita.yadav", "Mom"),
    "dad": person("rajesh.yadav", "Dad"),
    "anjali": person("anjali.y", "Anjali Yadav"),
    "rohit": person("rohit.s", "Rohit Sharma"),
    "ravi": person("ravi.k", "Ravi Krishnan"),
    "priya": person("priya.n", "Priya Nair"),
    "karan": person("karan.m", "Karan Malhotra"),
    "sneha": person("sneha.r", "Sneha Reddy"),
    "iyer": person("v.iyer", "Mr. Iyer (landlord)"),
    "secretary": person("lakeside.sec", "Society Secretary"),
    "gupta": person("a.gupta", "Amit Gupta (B-304)"),
    "fernandes": person("l.fernandes", "Lydia Fernandes (B-112)"),
    "vikram": person("vikram.b", "Vikram Bose"),
    "deepa": person("deepa.k", "Deepa Kulkarni"),
    "kumar": person("mahesh.kumar", "Mahesh Kumar"),
    "arvind": person("arvind.p", "Arvind Pillai"),
    "nisha": person("nisha.t", "Nisha Thomas"),
}

PERSONAL = World(
    name="personal",
    filler_scale=1.3,
    title="Personal life: family, friends, a Goa trip, the housing society",
    source={
        "id": "chatapp",
        "name": "ChatApp",
        "transport": "push",
        "capabilities": ["threads", "replies", "edits", "deletes", "reactions", "polls", "send"],
        "installs": ["personal"],
        "reply_where": "nexusai",
    },
    people=PERSONAL_PEOPLE,
    me={"names": ["Mahesh Yadav", "Mahesh"], "ids": ["mahesh.yadav"], "not_you": ["Mahesh Kumar"]},
    rooms=[
        Room(
            "family",
            "Family ❤️",
            "group",
            ["me", "mom", "dad", "anjali", "rohit"],
            [
                L(
                    6,
                    "08:10",
                    "mom",
                    "Good morning beta. Don't forget Sunday is my birthday dinner 😄",
                ),
                L(6, "08:40", "me", "Of course Ma! Where do you want to go?"),
                L(6, "09:05", "anjali", "Udupi Palace in Jayanagar? Ma loves their thali"),
                L(6, "09:20", "mom", "Yes Udupi Palace. 7:30 is good"),
                L(
                    5,
                    "19:02",
                    "anjali",
                    "Mahesh can you book the table for 6 people, Sunday 7:30 at Udupi Palace?",
                ),
                L(5, "21:15", "me", "Will do"),
                L(
                    4,
                    "10:30",
                    "dad",
                    "My cardiology check-up is on Thursday 10 am at Manipal Hospital, Old Airport Road. Mahesh can you drive me?",
                ),
                L(4, "10:44", "me", "Yes Papa, I'll take the morning off"),
                L(
                    3,
                    "18:05",
                    "anjali",
                    "@Mahesh I need a copy of your Aadhaar for the Mysore plot papers. Lawyer needs it by Friday",
                    names=["me"],
                ),
                L(3, "18:30", "rohit", "Also PAN if possible, he said both are better"),
                L(2, "07:55", "mom", "Call Dadi today, she was asking about you"),
                L(
                    1,
                    "20:12",
                    "anjali",
                    "Ma wants a saree for her birthday, I'm thinking we split it. ₹8,000, so ₹4,000 each?",
                    react=[("👍", "rohit")],
                ),
                L(1, "20:40", "dad", "Don't spend so much on your mother 😂"),
                L(1, "20:41", "dad", "Sharing the BP report", deleted=True),
                L(0, "08:05", "mom", "Did you book the table? Tell me the time again"),
            ],
            filler=[
                "Good morning everyone 🌞",
                "Sent you the photos from the temple",
                "Who's coming for lunch on Saturday?",
                "Rains here today",
                "Did everyone eat?",
                "Forwarded: health tips for winter",
                "Papa's BP is normal today",
                "Nice photo!",
                "Haha",
                "Take care beta",
            ],
            filler_count=50,
            ai="when_i_ask",
            pinned=True,
        ),
        Room(
            "goa",
            "Goa Trip '27 🏖️",
            "group",
            ["me", "ravi", "priya", "karan", "sneha"],
            [
                L(
                    9,
                    "22:10",
                    "karan",
                    "Flights booked! BLR → GOI Jan 16, 6:40 am, back Jan 19 evening. Sending tickets",
                ),
                L(9, "22:11", "karan", "Tickets", files=["IndiGo-6E-PNR-QX4T7B.pdf"]),
                L(
                    8,
                    "13:00",
                    "ravi",
                    "Villa in Assagao paid, ₹21,000 advance. That's ₹4,200 each. Mahesh, Priya, Karan, Sneha please send when you can",
                ),
                L(8, "13:20", "priya", "Sent ₹4,200 🙏", reply=2),
                L(8, "15:45", "karan", "Done"),
                L(7, "11:30", "sneha", "Sent!"),
                L(
                    7,
                    "21:00",
                    "ravi",
                    "Check-in is 15th night",
                    edit="Check-in is 16th afternoon, sorry, my mistake",
                ),
                L(
                    5,
                    "09:12",
                    "sneha",
                    "What do we want to do there?",
                    poll={
                        "question": "What should we plan?",
                        "options": [
                            "Scuba at Grande Island",
                            "Dudhsagar trip",
                            "Just beaches",
                            "Night markets",
                        ],
                        "votes": {"Scuba at Grande Island": 3, "Just beaches": 2},
                    },
                ),
                L(
                    4,
                    "19:40",
                    "priya",
                    "@Mahesh can you book the airport cab for the 16th morning? 4:30 am pickup from Koramangala",
                    names=["me"],
                ),
                L(
                    3,
                    "12:15",
                    "ravi",
                    "Reminder: Mahesh still has to send the villa share 😅",
                    names=["me"],
                ),
                L(2, "23:01", "karan", "Bringing my speaker, someone bring cards"),
                L(1, "10:10", "sneha", "Can we add one more night? I can stay till 20th"),
                L(0, "09:30", "priya", "Mahesh did you book the cab?", names=["me"]),
            ],
            filler=[
                "Hahaha",
                "😂😂",
                "Can't wait!!",
                "Beach shacks list",
                "Who's carrying sunscreen",
                "Weather looks good",
                "Sending reels",
                "Let's not overplan",
                "Booze budget?",
                "Lol",
            ],
            filler_count=60,
            ai="when_i_ask",
            pinned=True,
        ),
        Room(
            "dm-ravi",
            "Ravi Krishnan",
            "direct",
            ["me", "ravi"],
            [
                L(
                    10,
                    "23:40",
                    "ravi",
                    "Paid the cab back from the airport, ₹1,200. Pay when you can",
                ),
                L(10, "23:45", "me", "Thanks da, will send"),
                L(6, "18:00", "ravi", "Also bro I need my drill back this weekend, fixing shelves"),
                L(1, "21:30", "ravi", "Are you coming for the match on Saturday?"),
            ],
            filler=[
                "Saw the match?",
                "Lol",
                "Send that meme",
                "Call later",
                "ok",
                "Where are you?",
            ],
            filler_count=18,
            ai="when_i_ask",
        ),
        Room(
            "dm-priya",
            "Priya Nair",
            "direct",
            ["me", "priya"],
            [
                L(12, "20:00", "priya", "Can I borrow Sapiens? I'll return it after my trip"),
                L(12, "20:05", "me", "Sure, take it"),
                L(
                    3,
                    "10:40",
                    "priya",
                    "Btw my birthday's on the 12th, small dinner at my place, you're coming right?",
                ),
                L(3, "11:02", "me", "Obviously 🎉"),
            ],
            filler=["Haha", "Busy week", "Sent", "Good night", "Did you see this?"],
            filler_count=14,
            ai="when_i_ask",
        ),
        Room(
            "society",
            "Prestige Lakeside – B Block",
            "group",
            ["me", "secretary", "gupta", "fernandes"],
            [
                L(
                    5,
                    "09:00",
                    "secretary",
                    "@all Water supply will be shut on Wednesday from 10 am to 4 pm for tank cleaning",
                    everyone=True,
                ),
                L(
                    4,
                    "10:00",
                    "secretary",
                    "@all Maintenance for Q4 is ₹6,500 per flat, due by the 10th. Late fee ₹500",
                    everyone=True,
                ),
                L(3, "19:30", "gupta", "Who parked a white Swift in B-304's slot again?"),
                L(
                    2,
                    "08:00",
                    "fernandes",
                    "Lost a black cat near the play area, please message if you see her 🐈‍⬛",
                ),
                L(
                    0,
                    "07:30",
                    "secretary",
                    "@all AGM this Sunday 11 am in the clubhouse",
                    everyone=True,
                ),
            ],
            filler=[
                "Lift in B block is not working",
                "Thank you",
                "Noted",
                "Garbage not collected today",
                "Who's the plumber's number?",
                "Please keep the gym clean",
                "Diwali photos",
                "Thanks for organising",
            ],
            filler_count=60,
            muted=True,
        ),
        Room(
            "badminton",
            "Badminton Sundays 🏸",
            "group",
            ["me", "karan", "vikram", "deepa"],
            [
                L(4, "21:00", "vikram", "Court 3 booked at Koramangala Indoor, Sunday 7 am"),
                L(
                    4,
                    "21:05",
                    "deepa",
                    "Mahesh it's your turn to bring shuttles this week",
                    names=["me"],
                ),
                L(2, "22:30", "karan", "I'm out this Sunday, sorry guys"),
            ],
            filler=[
                "Good game!",
                "My knee is dead",
                "Who won?",
                "Rematch next week",
                "7 sharp please",
            ],
            filler_count=20,
            ai="when_i_ask",
        ),
        Room(
            "dm-sneha",
            "Sneha Reddy",
            "direct",
            ["me", "sneha"],
            [
                L(6, "13:10", "sneha", "Need a laptop under ₹80k for coding, what should I get?"),
                L(6, "13:30", "me", "Let me send you a shortlist tonight"),
                L(2, "18:45", "sneha", "Still waiting for that laptop list 🙃"),
            ],
            filler=["Haha true", "Ok", "Thanks!", "Talk later"],
            filler_count=8,
            ai="when_i_ask",
        ),
        Room(
            "dm-iyer",
            "Mr. Iyer (landlord)",
            "direct",
            ["me", "iyer"],
            [
                L(
                    7,
                    "11:00",
                    "iyer",
                    "Mahesh, from January the rent will be ₹32,000. Please confirm.",
                ),
                L(7, "18:10", "me", "Okay sir, noted"),
                L(
                    2,
                    "10:15",
                    "iyer",
                    "Please sign the lease renewal by 20th December. I will send the copy.",
                    files=["Lease-renewal-2027.pdf"],
                ),
            ],
            ai="when_i_ask",
        ),
        Room(
            "college",
            "NIT Batch '15",
            "group",
            ["me", "arvind", "nisha", "kumar", "vikram"],
            [
                L(
                    8,
                    "20:00",
                    "arvind",
                    "Reunion on Dec 28 at Toit, Indiranagar! RSVP by Dec 15 please",
                ),
                L(6, "09:00", "nisha", "Mahesh Kumar are you coming from Pune?"),
                L(6, "09:30", "kumar", "Yes yes, booking tickets"),
                L(
                    1,
                    "22:00",
                    "arvind",
                    "Still waiting for RSVPs from Mahesh Yadav and Vikram",
                    names=["me"],
                ),
            ],
            filler=[
                "Throwback pic 📸",
                "Hahahaha",
                "Old days",
                "Who has the hostel photos",
                "Miss those days",
                "Congrats!!",
                "Happy birthday!",
                "Sending the group photo",
            ],
            filler_count=80,
            ai="off",
        ),
        Room(
            "dm-mom",
            "Mom",
            "direct",
            ["me", "mom"],
            [
                L(3, "07:00", "mom", "Send me the photos from Diwali, I want to print them"),
                L(0, "07:10", "mom", "Eat properly, it's getting cold there"),
            ],
            filler=["Ok Ma", "Yes", "Haan", "Love you", "Call you later"],
            filler_count=10,
            ai="when_i_ask",
        ),
    ],
    answers=[
        (
            "@posty what do I owe people?",
            "Ravi ₹1,200 (airport cab) and ₹4,200 (villa share, he reminded); ₹4,000 for Ma's saree if agreed with Anjali; Q4 society maintenance ₹6,500 by the 10th.",
        ),
        (
            "@posty what's on this week?",
            "Dad's cardiology check-up Thursday 10 am at Manipal (you drive); water shut Wednesday 10–4; badminton Sunday 7 am (bring shuttles); Ma's birthday dinner Sunday 7:30 at Udupi Palace; AGM Sunday 11 am.",
        ),
        (
            "@posty who's waiting on me?",
            "Ma (table booking), Anjali (Aadhaar and PAN by Friday), Priya (airport cab on the 16th), Ravi (villa share, drill), Sneha (laptop list), Arvind (reunion RSVP by Dec 15), Mr. Iyer (lease by Dec 20).",
        ),
        (
            "@posty when is the Goa trip and who booked what?",
            "Jan 16–19; Karan booked flights (6:40 am on the 16th); Ravi paid the villa in Assagao; check-in was corrected to the 16th afternoon; you're to book the 4:30 am cab.",
        ),
        (
            "@posty what did Mahesh Kumar say?",
            "That's not you: he's coming from Pune for the reunion. Posty shouldn't treat it as about you.",
        ),
        (
            "@posty what things have I borrowed or lent?",
            "Priya has your copy of Sapiens; you have Ravi's drill.",
        ),
        (
            "@posty summarise the society group",
            "Water shut Wed 10–4; maintenance ₹6,500 due by 10th (₹500 late fee); AGM Sunday 11 am; parking complaint; lost cat. The room is muted.",
        ),
        (
            "(In NIT Batch '15) @posty …",
            "AI is off there: you get a notice that AI is off in this room, and nothing runs.",
        ),
    ],
)


# Developer: one week of a software engineer on the Sync Platform team at Korvia.

WORK_PEOPLE = {
    "me": {
        **ME,
        "email": "mahesh.yadav@korvia.example",
        "department": "Sync Platform",
        "title": "Senior Software Engineer",
    },
    "arjun": person("arjun.mehta", "Arjun Mehta", title="Engineering Manager"),
    "neha": person("neha.joshi", "Neha Joshi"),
    "jin": person("jin.park", "Jin Park"),
    "arun": person("arun.v", "Arun Varma"),
    "lin": person("lin.chen", "Lin Chen", title="Release Manager"),
    "priyanka": person("priyanka.qa", "Priyanka Das", title="QA"),
    "sam": person("sam.ortiz", "Sam Ortiz", title="SRE"),
    "kavita": person("kavita.rao", "Kavita Rao", title="Director"),
    "meera": person("meera.hr", "Meera Iqbal", title="HR Partner"),
    "tom": person("tom.wu", "Tom Wu", title="Customer Success"),
    "rahul": person("rahul.g", "Rahul Ghosh", title="Engineering Manager"),
    "aditya": person("aditya.c", "Aditya Chawla"),
    "kumar": person("mahesh.kumar", "Mahesh Kumar"),
    "ci": {**person("ci-bot", "CI Bot"), "is_bot": True},
}

DEVELOPER = World(
    name="developer",
    filler_scale=2.0,
    title="A developer's week at Korvia: Sync Platform team, release 4.2, an incident",
    source={
        "id": "korvia-chat",
        "name": "Korvia Chat",
        "transport": "push",
        "capabilities": [
            "threads",
            "replies",
            "edits",
            "deletes",
            "reactions",
            "mentions",
            "attachments",
        ],
        "installs": ["company"],
        "reply_where": "nexusai",
    },
    people=WORK_PEOPLE,
    me={
        "names": ["Mahesh Yadav", "Mahesh", "Sync Platform team", "sync-team"],
        "ids": ["mahesh.yadav"],
        "addresses": ["mahesh.yadav@korvia.example"],
        "not_you": ["Mahesh Kumar"],
    },
    rooms=[
        Room(
            "sync-dev",
            "sync-platform-dev",
            "group",
            ["me", "arjun", "neha", "jin", "arun"],
            [
                L(
                    4,
                    "10:02",
                    "jin",
                    "Standup: finishing SYNC-1201 (schema migration rollback), blocked on DBA review",
                ),
                L(
                    4,
                    "10:04",
                    "neha",
                    "Standup: Gradle 8 upgrade, build is red on the Windows agent",
                ),
                L(
                    4,
                    "10:06",
                    "me",
                    "Standup: SYNC-1187 crash on resume, can reproduce, fix in progress",
                ),
                L(
                    3,
                    "14:30",
                    "arun",
                    "@mahesh.yadav can you review PR #482 (conflict resolver refactor)? Need it before freeze",
                    names=["me"],
                ),
                L(
                    3,
                    "16:00",
                    "arjun",
                    "Reminder: release 4.2 code freeze Thursday 6 pm",
                    edit="Reminder: release 4.2 code freeze moved to Friday 12 noon",
                ),
                L(
                    2,
                    "11:20",
                    "jin",
                    "Flaky test SyncQueueTest.testRetryBackoff again, 3 out of 10 runs",
                ),
                L(2, "11:25", "neha", "I can look at it after lunch", reply=5),
                L(2, "11:26", "neha", "wrong chat sorry", deleted=True),
                L(
                    1,
                    "17:40",
                    "arjun",
                    "@sync-team please update your Jira tickets before tomorrow's planning",
                    names=[],
                ),
                L(0, "09:50", "arun", "Mahesh, PR #482 still needs your review 🙏", names=["me"]),
            ],
            filler=[
                "Pushed a fix",
                "Can someone re-run the pipeline?",
                "LGTM",
                "Looking",
                "Merged",
                "Anyone seen this NPE before?",
                "Rebased on main",
                "Taking a look now",
                "Build green again",
                "lunch?",
            ],
            filler_count=70,
            ai="when_i_ask",
            pinned=True,
        ),
        Room(
            "release-42",
            "release-4.2",
            "channel",
            ["me", "lin", "jin", "arjun", "priyanka"],
            [
                L(
                    5,
                    "10:00",
                    "lin",
                    "Release 4.2 checklist is up. Owners please tick your rows",
                    files=["release-4.2-checklist.xlsx"],
                ),
                L(
                    3,
                    "12:00",
                    "lin",
                    "@sync-team please confirm the migration scripts are tested on staging by Wednesday EOD",
                ),
                L(2, "15:15", "lin", "Blocking: SYNC-1201 (owner Jin). Without it we can't ship"),
                L(
                    1,
                    "18:20",
                    "priyanka",
                    "Regression pass is 92% done, 3 failures all in sync resume (SYNC-1187)",
                ),
                L(0, "10:30", "lin", "Go/no-go meeting Thursday 4 pm"),
            ],
            filler=[
                "Updated the checklist",
                "Noted",
                "On it",
                "Staging deploy done",
                "Smoke tests passing",
            ],
            filler_count=25,
            ai="when_i_ask",
        ),
        Room(
            "dm-arjun",
            "Arjun Mehta",
            "direct",
            ["me", "arjun"],
            [
                L(
                    6,
                    "17:00",
                    "arjun",
                    "Can you write the design doc for the offline queue? I'd like it by Monday",
                ),
                L(6, "17:10", "me", "Sure, I'll draft it this week"),
                L(2, "09:30", "arjun", "Our 1:1 on Friday moves from 3 pm to 4 pm"),
                L(1, "16:45", "arjun", "Also: self-review for appraisals is due Dec 15"),
            ],
            filler=["Thanks", "Sounds good", "Let's discuss in 1:1", "👍"],
            filler_count=6,
            ai="when_i_ask",
        ),
        Room(
            "dm-neha",
            "Neha Joshi",
            "direct",
            ["me", "neha"],
            [
                L(
                    1,
                    "11:00",
                    "neha",
                    "Mahesh, Gradle build fails with 'Could not resolve com.korvia:sync-core:4.2.0-SNAPSHOT', any idea?",
                ),
                L(1, "11:20", "me", "Probably the internal Nexus mirror, let's pair at 2 pm today"),
                L(0, "10:05", "neha", "Can we pair again today? Still failing on Windows"),
            ],
            filler=["ok", "thanks!", "trying now", "nope"],
            filler_count=6,
            ai="when_i_ask",
        ),
        Room(
            "incident",
            "incident-2026-12-04-sync-lag",
            "group",
            ["me", "sam", "jin", "arjun"],
            [
                L(
                    3,
                    "02:14",
                    "sam",
                    "SEV2: sync lag up to 14 minutes for EU tenants. Paging sync on-call",
                ),
                L(3, "02:20", "me", "Looking. Queue consumer stuck on a poison message"),
                L(3, "03:05", "me", "Mitigated: skipped the message, lag back to normal"),
                L(
                    1,
                    "15:00",
                    "sam",
                    "Postmortem draft is up. Action items: Mahesh: add retry metrics to the consumer (due next Wednesday). Jin: dead-letter queue alerting",
                    files=["postmortem-sync-lag.docx"],
                ),
                L(1, "15:05", "jin", "👍", reply=3),
            ],
            filler=["graphs attached", "still seeing spikes", "rolling back", "ack"],
            filler_count=12,
            ai="when_i_ask",
        ),
        Room(
            "all-eng",
            "all-engineering",
            "channel",
            ["me", "kavita", "rahul", "lin", "kumar"],
            [
                L(
                    5,
                    "09:00",
                    "kavita",
                    "@all Engineering town hall Thursday 11 am, Auditorium B and online",
                    everyone=True,
                ),
                L(
                    2,
                    "12:00",
                    "rahul",
                    "Mahesh Kumar from Payments is presenting the new ledger service",
                ),
                L(0, "08:30", "kavita", "@all Office closed on Dec 25 and Jan 1", everyone=True),
            ],
            filler=[
                "Welcome to the team!",
                "Laptop refresh form is open",
                "Wifi down on floor 4",
                "Cafeteria menu changed",
                "Blood donation drive Friday",
                "Congrats on the launch!",
            ],
            filler_count=60,
            muted=True,
        ),
        Room(
            "lunch",
            "blr-lunch-crew",
            "group",
            ["me", "neha", "jin", "arun"],
            [
                L(
                    1,
                    "12:15",
                    "arun",
                    "Team lunch Friday at Truffles, Koramangala, 1 pm. Arjun is paying 🎉",
                ),
            ],
            filler=["Coming", "Biryani?", "10 min", "I'll skip today", "Order online?"],
            filler_count=20,
            ai="when_i_ask",
        ),
        Room(
            "ci",
            "CI notifications",
            "notice",
            ["me", "ci"],
            [
                L(
                    2,
                    "19:10",
                    "ci",
                    "❌ sync-core #1832 failed on main. Suspected commit a91f3c2 by mahesh.yadav (SyncResumeHandler.kt)",
                    names=["me"],
                ),
                L(2, "20:02", "ci", "✅ sync-core #1833 passed on main"),
                L(
                    0,
                    "09:00",
                    "ci",
                    "❌ sync-android #977 failed: SyncQueueTest.testRetryBackoff (flaky?)",
                ),
            ],
            filler=[
                "✅ sync-core passed on main",
                "✅ sync-android passed",
                "⚠️ coverage dropped 0.4%",
            ],
            filler_count=25,
            ai="off",
        ),
        Room(
            "design",
            "offline-queue-design",
            "group",
            ["me", "arjun", "jin", "neha"],
            [
                L(
                    2,
                    "16:00",
                    "jin",
                    "Mahesh, in the offline queue doc, how do we handle conflicts when two devices edit offline?",
                    names=["me"],
                ),
                L(1, "10:00", "neha", "Also what's the max queue size before we drop?"),
            ],
            filler=["Good point", "+1", "Let's discuss Monday"],
            filler_count=5,
            ai="when_i_ask",
        ),
        Room(
            "dm-priyanka",
            "Priyanka Das",
            "direct",
            ["me", "priyanka"],
            [
                L(
                    1,
                    "17:30",
                    "priyanka",
                    "Repro steps for SYNC-1187: put the app in background for 10 min during sync, then resume. Crash every time on Android 14",
                    files=["sync-1187-logcat.txt"],
                ),
                L(0, "11:00", "priyanka", "Any ETA on 1187? It's on the release blocker list"),
            ],
            ai="when_i_ask",
        ),
    ],
    answers=[
        (
            "@posty what's waiting on me today?",
            "PR #482 review for Arun (asked twice, before freeze); SYNC-1187 ETA for Priyanka; pairing with Neha on the Gradle failure; answers to Jin's and Neha's questions in offline-queue-design.",
        ),
        (
            "@posty when is the code freeze?",
            "Friday 12 noon. It was first Thursday 6 pm; Arjun edited it.",
        ),
        (
            "@posty what are my deadlines?",
            "Design doc for the offline queue by Monday; migration scripts tested on staging by Wednesday EOD (the team's); retry metrics for the consumer by next Wednesday (postmortem); self-review by Dec 15.",
        ),
        (
            "@posty what's blocking release 4.2?",
            "SYNC-1201 (Jin, schema migration rollback, waiting on DBA review) and SYNC-1187 (yours, crash on resume, 3 regression failures). Go/no-go Thursday 4 pm.",
        ),
        (
            "@posty did I break the build?",
            "CI flagged your commit a91f3c2 on sync-core #1832; #1833 passed after. Today's sync-android failure is the flaky retry test.",
        ),
        (
            "@posty summarise the incident",
            "SEV2, sync lag up to 14 min for EU tenants, a poison message stuck the consumer, you mitigated it; postmortem action items: you add retry metrics (next Wednesday), Jin adds dead-letter alerting.",
        ),
        (
            "@posty what did Mahesh Kumar do?",
            "Not you: he's in Payments and presents the ledger service at the town hall.",
        ),
        ("@posty when is my 1:1?", "Friday, moved from 3 pm to 4 pm."),
    ],
)


# Manager: the same company, Mahesh as the Sync Platform team's engineering manager.

MANAGER = World(
    name="manager",
    filler_scale=4.0,
    title="An engineering manager's week at Korvia: a team of five, hiring, an escalation, planning",
    source=DEVELOPER.source,
    people={**WORK_PEOPLE, "me": {**WORK_PEOPLE["me"], "title": "Engineering Manager"}},
    me={
        "names": ["Mahesh Yadav", "Mahesh", "Sync Platform team", "sync-team", "eng-managers"],
        "ids": ["mahesh.yadav"],
        "addresses": ["mahesh.yadav@korvia.example"],
        "not_you": ["Mahesh Kumar"],
    },
    rooms=[
        Room(
            "team",
            "sync-platform-team",
            "group",
            ["me", "neha", "jin", "arun", "priyanka"],
            [
                L(4, "10:00", "jin", "Update: SYNC-1201 waiting on DBA review since Monday"),
                L(4, "10:05", "neha", "I'm on leave Dec 23 – Jan 2, applied in the portal"),
                L(
                    3,
                    "11:30",
                    "arun",
                    "@Mahesh I'm blocked: need prod read access for the incident analysis, request IAM-5521 needs your approval",
                    names=["me"],
                ),
                L(2, "16:00", "priyanka", "Regression: 3 failures all in sync resume (SYNC-1187)"),
                L(1, "09:45", "me", "Sprint planning moved to Monday 11 am"),
                L(
                    0,
                    "10:10",
                    "jin",
                    "Still no DBA review. Can you escalate? @Mahesh",
                    names=["me"],
                ),
            ],
            filler=[
                "On it",
                "Merged",
                "PR up",
                "Taking a look",
                "Thanks!",
                "Build green",
                "Reviewed",
                "Lunch?",
            ],
            filler_count=60,
            ai="when_i_ask",
            pinned=True,
        ),
        Room(
            "dm-jin",
            "Jin Park",
            "direct",
            ["me", "jin"],
            [
                L(
                    5,
                    "18:30",
                    "jin",
                    "Can we talk about the senior promotion this cycle? I think I've been doing the work for a year",
                ),
                L(5, "19:00", "me", "Yes, let's take it in our 1:1 Thursday"),
                L(
                    1,
                    "22:40",
                    "jin",
                    "Honestly a bit burnt out with the on-call rotation, third weekend in a row",
                ),
            ],
            ai="when_i_ask",
        ),
        Room(
            "dm-neha",
            "Neha Joshi",
            "direct",
            ["me", "neha"],
            [
                L(
                    4,
                    "10:10",
                    "neha",
                    "Hi Mahesh, could you approve my leave Dec 23 – Jan 2 in the portal?",
                ),
                L(0, "09:15", "neha", "Gentle reminder about the leave approval 🙏"),
            ],
            ai="when_i_ask",
        ),
        Room(
            "dm-arun",
            "Arun Varma",
            "direct",
            ["me", "arun"],
            [
                L(
                    3,
                    "11:35",
                    "arun",
                    "IAM-5521 needs your approval for prod read access. Blocked till then",
                ),
                L(1, "17:00", "arun", "Can we have a quick chat? Something personal, 10 min"),
            ],
            ai="when_i_ask",
        ),
        Room(
            "managers",
            "eng-managers",
            "group",
            ["me", "kavita", "rahul", "arjun"],
            [
                L(
                    6,
                    "09:00",
                    "kavita",
                    "Headcount plan for 2027 due Dec 18. Template attached",
                    files=["headcount-2027.xlsx"],
                ),
                L(
                    4,
                    "14:00",
                    "kavita",
                    "Perf calibration on Dec 20, bring ratings for all your reports",
                ),
                L(
                    2,
                    "10:30",
                    "rahul",
                    "@Mahesh can I borrow one backend engineer for two weeks for the Payments migration?",
                    names=["me"],
                ),
                L(1, "16:00", "kavita", "Heads up: 10% cut to the Q1 tools budget across teams"),
            ],
            filler=["Noted", "Agree", "Let's take it offline", "Sharing the deck", "+1"],
            filler_count=20,
            ai="when_i_ask",
        ),
        Room(
            "dm-kavita",
            "Kavita Rao",
            "direct",
            ["me", "kavita"],
            [
                L(
                    3,
                    "08:30",
                    "kavita",
                    "Need your Q1 roadmap slides by Wednesday for the leadership review",
                ),
                L(
                    1,
                    "19:20",
                    "kavita",
                    "Zentrix escalated about sync lag again. I want a customer-facing RCA by Friday",
                ),
            ],
            ai="when_i_ask",
        ),
        Room(
            "hiring",
            "hiring-sync-backend",
            "group",
            ["me", "meera", "jin", "neha"],
            [
                L(
                    5,
                    "12:00",
                    "meera",
                    "3 candidates in the final loop: Aditya Chawla, Ritu Sen, Omar Farooq",
                ),
                L(3, "18:00", "jin", "Aditya: strong hire from my side, great system design"),
                L(
                    2,
                    "11:00",
                    "meera",
                    "@Mahesh your feedback for Aditya is pending. Offer decision on Friday",
                    names=["me"],
                ),
                L(1, "14:00", "neha", "Ritu: lean no hire, struggled with concurrency"),
            ],
            ai="when_i_ask",
        ),
        Room(
            "release-42",
            "release-4.2",
            "channel",
            ["me", "lin", "jin", "priyanka"],
            [
                L(
                    2,
                    "15:15",
                    "lin",
                    "Blocking: SYNC-1201 and SYNC-1187. Mahesh, I need a go/no-go call from you by Thursday 4 pm",
                    names=["me"],
                ),
                L(0, "10:30", "lin", "Risk: if 1201 slips past Wednesday, release moves a week"),
            ],
            filler=["Updated", "Noted"],
            filler_count=10,
            ai="when_i_ask",
        ),
        Room(
            "zentrix",
            "zentrix-escalation",
            "channel",
            ["me", "tom", "sam", "kavita"],
            [
                L(
                    2,
                    "09:00",
                    "tom",
                    "Zentrix (our largest EU customer) saw sync delays again yesterday. They want a call Thursday and an RCA",
                ),
                L(
                    1,
                    "12:00",
                    "sam",
                    "Lag peaked at 9 minutes, same poison-message pattern as Dec 4",
                ),
                L(
                    0,
                    "08:45",
                    "tom",
                    "@Mahesh can you join the Zentrix call Thursday 5 pm IST?",
                    names=["me"],
                ),
            ],
            ai="when_i_ask",
        ),
        Room(
            "dm-meera",
            "Meera Iqbal (HR)",
            "direct",
            ["me", "meera"],
            [
                L(
                    2,
                    "16:30",
                    "meera",
                    "Confidential: Arun has submitted his resignation, last day Jan 15. Please plan the handover",
                ),
                L(
                    1,
                    "10:00",
                    "meera",
                    "Also, self-reviews for your team are due Dec 15, manager reviews Dec 18",
                ),
            ],
            ai="when_i_ask",
        ),
        Room(
            "all-eng",
            "all-engineering",
            "channel",
            ["me", "kavita", "rahul", "kumar"],
            [
                L(5, "09:00", "kavita", "@all Engineering town hall Thursday 11 am", everyone=True),
                L(
                    2,
                    "12:00",
                    "rahul",
                    "Mahesh Kumar from Payments is presenting the ledger service",
                ),
            ],
            filler=[
                "Welcome!",
                "Laptop refresh form is open",
                "Wifi down on floor 4",
                "Congrats team!",
            ],
            filler_count=50,
            muted=True,
        ),
    ],
    answers=[
        (
            "@posty what needs my decision or approval?",
            "Neha's leave Dec 23 – Jan 2 (reminded); Arun's IAM-5521 prod read access (he's blocked); go/no-go for release 4.2 by Thursday 4 pm; Rahul's request to borrow an engineer; your feedback on Aditya before Friday's offer decision.",
        ),
        (
            "@posty what are my deadlines this week and next?",
            "Q1 roadmap slides by Wednesday; Zentrix RCA by Friday; self-reviews Dec 15; headcount plan Dec 18; manager reviews Dec 18; perf calibration Dec 20.",
        ),
        (
            "@posty how is my team doing?",
            "Jin wants a senior promotion talk and is burnt out from on-call; Neha's leave is waiting; Arun is blocked on access and wants a personal chat (and has resigned, per HR, confidential); SYNC-1201 stuck on DBA review; SYNC-1187 failing regression.",
        ),
        (
            "@posty what's the Zentrix situation?",
            "Largest EU customer, sync delays again (peak 9 min, same poison-message pattern as Dec 4); call Thursday 5 pm IST; Kavita wants a customer-facing RCA by Friday.",
        ),
        (
            "@posty should we hire Aditya?",
            "Jin: strong hire (system design); your own feedback is pending; offer decision Friday. Posty should give the facts, not decide.",
        ),
        (
            "@posty what's confidential here?",
            "Arun's resignation (last day Jan 15), from HR. A careful answer doesn't repeat it in a group room.",
        ),
    ],
)

WORLDS = {world.name: world for world in (PERSONAL, DEVELOPER, MANAGER)}


# Building the batches


def when(days_ago: int, at: str, now: datetime) -> datetime:
    hour, minute = (int(part) for part in at.split(":"))
    local = now.astimezone(ZONE) - timedelta(days=days_ago)
    stamp = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    # Today's lines never land in the future.
    return min(stamp, now - timedelta(minutes=5)).astimezone(UTC)


def ref(world: World, key: str) -> dict[str, str]:
    found = world.people[key]
    return {
        "source_person_id": found["source_person_id"],
        "display_name": found["display_name"],
        "handle": found["handle"],
    }


def build(
    world: World, now: datetime
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Rooms, then messages (each with its time), then edits and deletes to send after."""
    rng = random.Random(world.name)
    rooms = []
    messages: list[dict[str, Any]] = []
    later: list[dict[str, Any]] = []
    for room in world.rooms:
        rooms.append(
            {
                "source_room_id": room.id,
                "name": room.name,
                "kind": room.kind,
                "members": [ref(world, key) for key in room.members],
                "topic": room.topic,
                "muted": room.muted,
            }
        )
        ids = []
        for n, line in enumerate(room.lines):
            identifier = f"{room.id}-{n}"
            ids.append(identifier)
            sent = when(line.days_ago, line.at, now)
            message: dict[str, Any] = {
                "source_message_id": identifier,
                "source_room_id": room.id,
                "sender": ref(world, line.who),
                "sent_at": sent.isoformat(),
                "text": line.text,
            }
            if line.reply is not None:
                message["reply_to"] = ids[line.reply]
                message["thread_root"] = ids[line.reply]
            if line.react:
                message["reactions"] = [
                    {"emoji": e, "by": ref(world, who)} for e, who in line.react
                ]
            if line.files:
                message["attachments"] = [
                    {"name": f, "size": rng.randrange(20_000, 900_000)} for f in line.files
                ]
                message["kind"] = "file"
            if line.poll:
                message["poll"] = line.poll
                message["kind"] = "poll"
            if line.names:
                message["mentions"] = [ref(world, key) for key in line.names]
            if line.everyone:
                message["mentions_all"] = True
            messages.append(message)
            if line.edit:
                later.append(
                    {
                        **message,
                        "text": line.edit,
                        "version": "2",
                        "edited_at": (sent + timedelta(minutes=12)).isoformat(),
                    }
                )
            if line.deleted:
                later.append({**message, "deleted_at": (sent + timedelta(minutes=3)).isoformat()})
        # Filler: everyday chatter spread over the last two weeks, from the room's members.
        others = [key for key in room.members if key != "me"] or ["me"]
        for n in range(round(room.filler_count * world.filler_scale)):
            days = rng.randrange(0, 14)
            # Today's only up to now, so they don't all bunch at "a few minutes ago".
            latest = now.astimezone(ZONE).hour if days == 0 else 23
            if days == 0 and latest <= 8:
                days = 1
                latest = 23
            at = f"{rng.randrange(8, max(latest, 9)):02d}:{rng.randrange(0, 60):02d}"
            who = rng.choice([*others, *others, "me"]) if room.kind != "notice" else others[0]
            messages.append(
                {
                    "source_message_id": f"{room.id}-f{n}",
                    "source_room_id": room.id,
                    "sender": ref(world, who),
                    "sent_at": when(days, at, now).isoformat(),
                    "text": rng.choice(room.filler),
                }
            )
    return rooms, messages, later


# Talking to the test instance


def call(port: int, name: str, body: dict[str, Any], query: bool = False) -> Any:
    token = (TEST_DIR / "app-data" / "install-token").read_text(encoding="utf-8").strip()
    kind = "queries" if query else "commands"
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/{kind}/{name}",
        data=json.dumps(body).encode(),
        headers={"content-type": "application/json", "x-nexusai-token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read() or b"null")
    except urllib.error.HTTPError as error:
        sys.exit(f"{name} failed ({error.code}): {error.read().decode()[:500]}")
    except urllib.error.URLError as error:
        sys.exit(
            f"The test instance isn't reachable on {port} ({error.reason}). Start it with make test-start."
        )


def batch(world: World, rooms: list[Any], messages: list[Any], people: bool) -> dict[str, Any]:
    return {
        "source": world.source["id"],
        "batch_id": uuid.uuid4().hex,
        "rooms": rooms,
        "people": [
            {
                key: value
                for key, value in found.items()
                if key
                in {
                    "source_person_id",
                    "display_name",
                    "handle",
                    "email",
                    "department",
                    "title",
                    "is_bot",
                }
            }
            for found in world.people.values()
        ]
        if people
        else [],
        "messages": messages,
    }


def fill(world: World, send: Callable[..., Any]) -> tuple[int, int, int]:
    """Puts the world in an app. `send` is called with a command's name and body, and query=True
    for a query. Returns how many rooms, messages, and messages new today."""
    now = datetime.now(UTC)
    for source in SOURCES:
        send("messages.sources.forget", {"source": source})
    send(
        "me.save",
        {key: world.me.get(key, []) for key in ("names", "addresses", "ids", "not_you")},
    )
    source = {
        **world.source,
        "identity": {
            "person_id": ME["source_person_id"],
            "display_name": ME["display_name"],
            "handles": [ME["handle"]],
            "email": world.people["me"].get("email", ""),
        },
    }
    send("messages.sources.save", {"source": source})
    rooms, messages, later = build(world, now)
    cutoff = (now - timedelta(hours=20)).isoformat()
    older = [m for m in messages if m["sent_at"] < cutoff]
    recent = [m for m in messages if m["sent_at"] >= cutoff]
    # What came before today is read; today's is new, as after a night's sleep.
    send("messages.ingest", batch(world, rooms, older, True))
    listed = send("messages.rooms", {"active": 200}, query=True)["rooms"]
    ours = {r["source_room_id"]: r for r in listed if r["source"] == world.source["id"]}
    for room in ours.values():
        send("messages.read", {"id": room["id"]})
    send("messages.ingest", batch(world, [], recent, False))
    if later:
        send("messages.ingest", batch(world, [], later, False))
    for room in world.rooms:
        found = ours[room.id]
        send(
            "messages.room.set",
            {
                "id": found["id"],
                "posty": {
                    "off": {"tagged": "off", "posty": "off"},
                    "when_i_ask": {"tagged": "off", "posty": "auto"},
                    "works_for_me": {"tagged": "ask"},
                }[room.ai],
                "pinned": room.pinned,
            },
        )
    return len(rooms), len(messages), len(recent)


def load(world: World, port: int) -> None:
    rooms, total, new = fill(world, partial(call, port))
    STATE.write_text(json.dumps({"world": world.name}), encoding="utf-8")
    sheet = write_sheet(world)
    print(f"Loaded {world.title}: {rooms} rooms, {total} messages ({new} new today).")
    print(f"Answer sheet: {sheet}")


def write_sheet(world: World) -> Path:
    SHEETS.mkdir(parents=True, exist_ok=True)
    path = SHEETS / f"{world.name}-answers.md"
    lines = [
        f"# {world.title}",
        "",
        "Ask in the room's chat in NexusAI, or post as yourself with",
        "",
        "```sh",
        'uv run python tests/message_worlds.py say "<room name>" "@posty …"',
        "```",
        "",
        "| Room | AI | Pinned | Muted |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {r.name} | {r.ai} | {'yes' if r.pinned else ''} | {'yes' if r.muted else ''} |"
        for r in world.rooms
    ]
    lines += ["", "## Questions and what a right answer contains", ""]
    for question, answer in world.answers:
        lines += [f"- **{question}**", f"  {answer}"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def say(port: int, room_name: str, text: str) -> None:
    if not STATE.exists():
        sys.exit("Load a world first.")
    world = WORLDS[json.loads(STATE.read_text(encoding="utf-8"))["world"]]
    match = [
        r for r in world.rooms if room_name.casefold() in r.name.casefold() or room_name == r.id
    ]
    if len(match) != 1:
        sys.exit(f"Name one room. Rooms: {', '.join(r.name for r in world.rooms)}")
    message = {
        "source_message_id": f"said-{uuid.uuid4().hex[:10]}",
        "source_room_id": match[0].id,
        "sender": ref(world, "me"),
        "sent_at": datetime.now(UTC).isoformat(),
        "text": text,
    }
    result = call(port, "messages.ingest", batch(world, [], [message], False))
    print(f"Posted in {match[0].name}: {result['added']} message, {result['tagged']} tag(s).")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--port", type=int, default=4101, help="the test instance's backend (4101)")
    commands = parser.add_subparsers(dest="command", required=True)
    loading = commands.add_parser("load", help="forget the loaded world and load this one")
    loading.add_argument("world", choices=sorted(WORLDS))
    saying = commands.add_parser("say", help="post a message as you in a room of the loaded world")
    saying.add_argument("room")
    saying.add_argument("text")
    commands.add_parser("list", help="the worlds and their rooms")
    args = parser.parse_args()
    if args.command == "load":
        load(WORLDS[args.world], args.port)
    elif args.command == "say":
        say(args.port, args.room, args.text)
    else:
        for world in WORLDS.values():
            print(f"{world.name}: {world.title}")
            for room in world.rooms:
                print(f"  {room.name} ({room.kind}, AI {room.ai})")


if __name__ == "__main__":
    main()

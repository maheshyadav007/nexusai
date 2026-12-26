"""The look in the person's documents that the app takes for each message they type, at the same
time as memory is searched (recall.py), so an agent starts from what's there instead of spending
steps finding it. No model, a second at most, and nothing given when nothing stands out."""

import re
import time
from collections.abc import Collection, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field

import structlog

from nexusai.contracts.agent import MemoryRow, PermissionMode
from nexusai.contracts.documents import DocumentRow
from nexusai.kernel.module import Context
from nexusai.modules.agent import citations, memory_rows, policy, recall
from nexusai.modules.agent.prompt_data import untrusted

log = structlog.get_logger()
LAYER = "Documents that may help"
WHERE_LAYER = "Where to look"
SECONDS = 1.0
MOST = 5
# A long message is mostly something pasted; what they want is said first.
READ_CHARS = 600
MOST_WORDS = 12
SHORTEST_WORD = 3
# A word in more emails than this says little about where the answer is.
MOST_MAIL = 50
# A question, however it's put, "falcon link" too. Anything else is a job, which finds its own way.
QUESTION = re.compile(
    r"\?|\b(?:where|who|whom|whose|which|when|how (?:do|does|can|to|should)|how$"
    r"|what(?:'s|’s|s| is| are)|link|url|address|folder|path|location|contact|owner)\b",
    re.I,
)
# A job that has such a word in it is still a job.
JOB = re.compile(
    r"^\W*(?:(?:can|could|would|will) you |please |pls |posty\W+)*"
    r"(?:add|archive|change|compare|create|delete|draft|forward|make|mark|move|open|remind|remove"
    r"|rename|reply|rewrite|save|schedule|send|set|summari[sz]e|translate|update|write)\b",
    re.I,
)
# Notes shown beside the question: the best few, so the one that answers stands out.
MOST_NOTES = 3
# How they ask rather than what about, so these find nothing worth finding.
ASKING = frozenset(
    "add all also and any anything ask attach attached back been before but can check chat could"  # noqa: SIM905
    " create day did does doing done doc docs document documents draft each email emails every"
    " everything file files find first for friday from get give going got had has have help her here"
    " him his how into just know last latest let like list look mail mails make many may message"
    " monday month more morning most much need new next now off one open other out over please"
    " posty read remind reply room said same saturday say see send sent set should show some"
    " something sunday sure take task tasks tell than thank thanks then there these thing things"
    " think thursday time today tomorrow tonight tuesday under update use using very want was way"
    " wednesday week were what when where which while who why will with work write year yes"
    " yesterday yet you".split()
)
# One at a time: while a slow one is still going, the next is skipped rather than piled on.
_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="first-look")


def asks(text: str) -> bool:
    return bool(QUESTION.search(text)) and not JOB.search(text)


def words_of(text: str) -> list[str]:
    """What the message is about, in the words they used."""
    found = re.findall(r"[^\W_]+", text[:READ_CHARS].casefold())
    kept = [
        w for w in found if len(w) >= SHORTEST_WORD and w not in ASKING and w not in recall.STOP
    ]
    return list(dict.fromkeys(kept))[:MOST_WORDS]


@dataclass(frozen=True)
class Seen:
    documents: list[DocumentRow] = field(default_factory=list)
    # Whether a question's documents were searched to the end, so finding none means there are none.
    searched: bool = False
    # Their question's words that are in their mail, and in how many emails.
    mail: dict[str, int] = field(default_factory=dict)


class Looking:
    """A look that's under way."""

    def __init__(self, work: Future[Seen]) -> None:
        self.work = work
        self.started = time.monotonic()

    def found(self) -> Seen:
        """What it found by now, or nothing: the reply never waits past the second."""
        try:
            return self.work.result(max(0.0, self.started + SECONDS - time.monotonic()))
        except TimeoutError:
            self.work.cancel()
            log.info("first_look_slow")
        except Exception:
            # Searching is a help, so its failing never stops the reply.
            log.warning("first_look_failed", exc_info=True)
        return Seen()


def start(ctx: Context, text: str, mode: PermissionMode, can: Collection[str]) -> Looking | None:
    """`can` is the tools this run has. None when there's nothing to go on, or nowhere to look."""
    words = words_of(text)
    in_documents = "search_documents" in can and _allowed(ctx, mode)
    question = asks(text[:READ_CHARS])
    in_mail = "search_mail" in can and question
    if not words or not (in_documents or in_mail):
        return None
    return Looking(
        _pool.submit(_look, ctx, words, text[:READ_CHARS], in_documents, in_mail, question)
    )


def _look(
    ctx: Context, words: list[str], text: str, in_documents: bool, in_mail: bool, question: bool
) -> Seen:
    from nexusai.modules.documents import module as documents
    from nexusai.modules.mail import store

    mail = store.emails_with(ctx.bus.db, words, MOST_MAIL) if in_mail else {}
    found = documents.look(ctx, words, text, MOST) if in_documents else []
    return Seen(found, in_documents and question, mail)


def _allowed(ctx: Context, mode: PermissionMode) -> bool:
    """By the same rule as search_documents, which nobody is asked about here."""
    db = ctx.bus.db
    permissions = policy.permissions_for_mode(policy.load_permissions(db), mode)
    if permissions.tools.get("search_documents") == "off":
        return False
    decided = policy.decide(
        "read",
        path=ctx.config.home / "documents",
        home=ctx.config.home,
        permissions=policy.for_tool(permissions, "search_documents"),
        untrusted=False,
    )
    return decided.verdict == "allow"


def layer(found: list[DocumentRow]) -> str:
    """Names, dates and one line each. The model opens what it needs with read_document."""
    lines = [
        " | ".join(
            part
            for part in (
                f"{citations.mark(citations.DOCUMENT, d.key)} {d.name}",
                d.date[:10],
                f"from {d.sender}" if d.sender else "",
                d.line or "",
            )
            if part
        )
        for d in found
    ]
    return (
        "The app searched their documents for this message. These may be about it; open one with"
        " read_document. Search again only in other words.\n" + untrusted("\n".join(lines))
    )


def where(seen: Seen, notes: Sequence[MemoryRow] = (), rooms: bool = False) -> str:
    """What's settled and what isn't, so a small model neither searches again for what a note
    says nor answers a question about their work without looking. One place decides it: told
    apart, "search first" won over the note every time (2026-12-26)."""
    said = []
    if seen.searched and not seen.documents:
        said.append("The app searched their documents for this message and nothing fits.")
    if seen.mail:
        words = ", ".join(f"{word} ({count})" for word, count in seen.mail.items())
        said.append(
            f"Their mail has emails with these words: {words}. "
            + (
                "If no note answers it, call"
                if notes
                else "Unless a document above answers it, call"
            )
            + f" search_mail{' and messages_search' if rooms else ''} before you reply, and answer from what you read, not from general"
            " knowledge."
        )
    if notes:
        told = untrusted("\n".join(memory_rows.found_line(row) for row in notes))
        said.insert(
            0,
            f"Found for them in an earlier chat:\n{told}\nIf one of these answers what they ask"
            " now, reply from it straight away, with where it was read as the marker. It was read"
            " there then, so don't search or open the source to check it, unless they ask for"
            " the latest.",
        )
    return "\n".join(said)


def notes_for(ctx: Context, text: str, pushed: Sequence[int]) -> list[MemoryRow]:
    """What agents found, of the notes this run is given, best first. Only for a question."""
    if not asks(text[:READ_CHARS]):
        return []
    rows = {row.id: row for row in memory_rows.listing(ctx, status="active")}
    found = [rows[one] for one in pushed if one in rows and rows[one].topic == memory_rows.FOUND]
    return found[:MOST_NOTES]

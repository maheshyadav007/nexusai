"""The look in the person's documents that the app takes for each message they type, at the same
time as memory is searched (recall.py), so an agent starts from what's there instead of spending
steps finding it. No model, a second at most, and nothing given when nothing stands out."""

import re
import time
from collections.abc import Collection
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field

import structlog

from nexusai.contracts.agent import PermissionMode
from nexusai.contracts.documents import DocumentRow
from nexusai.kernel.module import Context
from nexusai.modules.agent import citations, policy, recall
from nexusai.modules.agent.gateway import Layer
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
# A question, however it's put. Anything else is a job, which finds its own way.
QUESTION = re.compile(
    r"\?|\b(?:where|who|whom|whose|which|how (?:do|does|can|to|should)|what(?:'s|’s| is| are))\b",
    re.I,
)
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
    asks = bool(QUESTION.search(text[:READ_CHARS]))
    in_mail = "search_mail" in can and asks
    if not words or not (in_documents or in_mail):
        return None
    return Looking(_pool.submit(_look, ctx, words, text[:READ_CHARS], in_documents, in_mail, asks))


def _look(
    ctx: Context, words: list[str], text: str, in_documents: bool, in_mail: bool, asks: bool
) -> Seen:
    from nexusai.modules.documents import module as documents
    from nexusai.modules.mail import store

    mail = store.emails_with(ctx.bus.db, words, MOST_MAIL) if in_mail else {}
    found = documents.look(ctx, words, text, MOST) if in_documents else []
    return Seen(found, in_documents and asks, mail)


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


def where(seen: Seen) -> str:
    """What's settled and what isn't, so a small model neither searches what was searched nor
    answers a question about their work without looking. Counts only: no words of the mail."""
    said = []
    if seen.searched and not seen.documents:
        said.append("The app searched their documents for this message and nothing fits.")
    if seen.mail:
        words = ", ".join(f"{word} ({count})" for word, count in seen.mail.items())
        said.append(
            f"Their mail has emails with these words: {words}. Unless Memory or a document above"
            " answers it, call search_mail before you reply, and answer from what you read, not"
            " from general knowledge."
        )
    return " ".join(said)


def layers(seen: Seen) -> list[Layer]:
    return [
        Layer(name, text)
        for name, text in (
            (LAYER, layer(seen.documents) if seen.documents else ""),
            (WHERE_LAYER, where(seen)),
        )
        if text
    ]

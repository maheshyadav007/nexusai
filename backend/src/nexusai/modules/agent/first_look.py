"""The look in the person's documents that the app takes for each message they type, at the same
time as memory is searched (recall.py), so an agent starts from what's there instead of spending
steps finding it. No model, a second at most, and nothing given when nothing stands out."""

import re
import time
from concurrent.futures import Future, ThreadPoolExecutor

import structlog

from nexusai.contracts.agent import PermissionMode
from nexusai.contracts.documents import DocumentRow
from nexusai.kernel.module import Context
from nexusai.modules.agent import citations, policy, recall
from nexusai.modules.agent.prompt_data import untrusted

log = structlog.get_logger()
LAYER = "Documents that may help"
SECONDS = 1.0
MOST = 5
# A long message is mostly something pasted; what they want is said first.
READ_CHARS = 600
MOST_WORDS = 12
SHORTEST_WORD = 3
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


class Looking:
    """A look that's under way."""

    def __init__(self, work: Future[list[DocumentRow]]) -> None:
        self.work = work
        self.started = time.monotonic()

    def found(self) -> list[DocumentRow]:
        """What it found by now, or nothing: the reply never waits past the second."""
        try:
            return self.work.result(max(0.0, self.started + SECONDS - time.monotonic()))
        except TimeoutError:
            self.work.cancel()
            log.info("first_look_slow")
        except Exception:
            # Searching is a help, so its failing never stops the reply.
            log.warning("first_look_failed", exc_info=True)
        return []


def start(ctx: Context, text: str, mode: PermissionMode) -> Looking | None:
    """None when there's nothing to go on, or the person doesn't let agents search documents."""
    words = words_of(text)
    if not words or not _allowed(ctx, mode):
        return None
    return Looking(_pool.submit(_look, ctx, words, text[:READ_CHARS]))


def _look(ctx: Context, words: list[str], text: str) -> list[DocumentRow]:
    from nexusai.modules.documents import module as documents

    return documents.look(ctx, words, text, MOST)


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

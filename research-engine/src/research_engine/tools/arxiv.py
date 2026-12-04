"""arXiv as research tools, through its public API (export.arxiv.org). Standard library only.

Two tools: `arxiv_search` lists papers with their abstracts, and `arxiv_read` fetches one paper's
abstract by id. Both return abstracts, so the papers they return were fetched and may be cited
by their arXiv id (for example `arxiv:2401.12345`).

Both are external: a confidential book (see `Profile.confidential`) never sends them its idea.
"""

import re
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from typing import Any

from research_engine.contracts import Cost, ToolResult, ToolSpec

API = "https://export.arxiv.org/api/query"
ATOM = "{http://www.w3.org/2005/Atom}"
GAP = 3.0
"""arXiv asks for about three seconds between calls."""


def _text(e: ET.Element | None) -> str:
    return " ".join((e.text or "").split()) if e is not None else ""


def parse(xml: str) -> list[dict[str, str]]:
    """Papers in an arXiv Atom answer: id, title, date, authors and abstract."""
    papers = []
    for entry in ET.fromstring(xml).findall(f"{ATOM}entry"):
        raw = _text(entry.find(f"{ATOM}id")).rsplit("/abs/", 1)[-1]
        if not raw:
            continue
        pid = re.sub(r"v\d+$", "", raw).replace("/", ":")  # old ids: hep-th/9901001
        authors = [_text(a.find(f"{ATOM}name")) for a in entry.findall(f"{ATOM}author")]
        papers.append(
            {
                "id": f"arxiv:{pid}",
                "title": _text(entry.find(f"{ATOM}title")),
                "date": _text(entry.find(f"{ATOM}published"))[:10],
                "authors": ", ".join(authors[:4]) + (" et al." if len(authors) > 4 else ""),
                "abstract": _text(entry.find(f"{ATOM}summary")),
            }
        )
    return papers


def show(papers: list[dict[str, str]]) -> str:
    return "\n\n".join(
        f"[{p['id']}] {p['title']} ({p['date']}; {p['authors']})\n{p['abstract']}" for p in papers
    )


class ArxivTools:
    """`Tools` over arXiv. `fetch` is swappable for tests: it takes a URL and returns the body."""

    def __init__(self, fetch: Callable[[str], str] | None = None, max_results: int = 6) -> None:
        self.fetch = fetch or self._get
        self.max_results = max_results
        self._lock = threading.Lock()
        self._last = 0.0

    def _get(self, url: str) -> str:
        with self._lock:  # one call at a time, spaced as arXiv asks
            wait = self._last + GAP - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "research-engine"})
                with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 - fixed https host
                    return str(r.read().decode("utf-8"))
            finally:
                self._last = time.monotonic()

    def list(self) -> list[ToolSpec]:
        q = {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}
        return [
            ToolSpec(
                name="arxiv_search",
                role="papers",
                description="Search arXiv papers. Returns ids, titles, dates and abstracts; "
                "cite a paper by its id, e.g. arxiv:2401.12345.",
                input_schema=q,
                external=True,
            ),
            ToolSpec(
                name="arxiv_read",
                role="doc_read",
                description="Read one arXiv paper's abstract by id, e.g. arxiv:2401.12345.",
                input_schema={
                    "type": "object",
                    "properties": {"id": {"type": "string"}},
                    "required": ["id"],
                },
                external=True,
            ),
        ]

    def call(self, name: str, args: dict[str, Any]) -> ToolResult:
        if name == "arxiv_search":
            query = str(args.get("query", "")).strip()
            if not query:
                return ToolResult(ok=False, error="query is empty.")
            params = {
                "search_query": f"all:{query}",
                "max_results": str(self.max_results),
                "sortBy": "relevance",
            }
        elif name == "arxiv_read":
            pid = str(args.get("id", "")).strip().removeprefix("arxiv:").replace(":", "/")
            if not pid:
                return ToolResult(ok=False, error="id is empty.")
            params = {"id_list": pid}
        else:
            return ToolResult(ok=False, error=f"No tool {name!r}.")
        try:
            papers = parse(self.fetch(f"{API}?{urllib.parse.urlencode(params)}"))
        except Exception as e:
            return ToolResult(ok=False, error=f"arXiv did not answer: {type(e).__name__}: {e}")
        if not papers:
            return ToolResult(ok=True, content="No papers found.", cost=Cost())
        ids = [p["id"] for p in papers]
        if name == "arxiv_search":  # a listing: nameable as search results, not citable
            return ToolResult(ok=True, content=show(papers), listed_ids=ids)
        return ToolResult(ok=True, content=show(papers), source_ids=ids)

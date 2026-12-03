"""Ready-made tools: arXiv (with a canned answer, no network) and combining tool sets."""

from research_engine.contracts import TaskResult
from research_engine.engine import Engine
from research_engine.store import MemoryStore
from research_engine.testing import FakeTools, FixedClock
from research_engine.tools import ArxivTools, Combined

FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2401.12345v2</id>
    <published>2024-01-22T00:00:00Z</published>
    <title>Sparse   Attention
      at Scale</title>
    <summary>We make sparse attention cheap.</summary>
    <author><name>A. One</name></author><author><name>B. Two</name></author>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/hep-th/9901001v1</id>
    <published>1999-01-01T00:00:00Z</published>
    <title>Old style</title>
    <summary>An old id.</summary>
  </entry>
</feed>"""


class Canned:
    def __init__(self) -> None:
        self.urls: list[str] = []

    def __call__(self, url: str) -> str:
        self.urls.append(url)
        return FEED


def test_search_returns_abstracts_that_may_be_cited() -> None:
    fetch = Canned()
    r = ArxivTools(fetch).call("arxiv_search", {"query": "sparse attention"})
    assert r.ok and r.source_ids == ["arxiv:2401.12345", "arxiv:hep-th:9901001"]
    assert "[arxiv:2401.12345] Sparse Attention at Scale (2024-01-22; A. One, B. Two)" in r.content
    assert "search_query=all%3Asparse+attention" in fetch.urls[0]


def test_read_takes_the_id_as_cited_old_style_too() -> None:
    fetch = Canned()
    tools = ArxivTools(fetch)
    assert tools.call("arxiv_read", {"id": "arxiv:2401.12345"}).ok
    tools.call("arxiv_read", {"id": "arxiv:hep-th:9901001"})
    assert "id_list=2401.12345" in fetch.urls[0] and "id_list=hep-th%2F9901001" in fetch.urls[1]


def test_arxiv_down_is_an_error_result_not_an_exception() -> None:
    def down(url: str) -> str:
        raise TimeoutError("timed out")

    r = ArxivTools(down).call("arxiv_search", {"query": "x"})
    assert not r.ok and "TimeoutError" in (r.error or "")
    assert not ArxivTools(down).call("arxiv_search", {"query": " "}).ok


def test_combined_tools_reach_each_part_and_a_cited_paper_passes_the_check() -> None:
    tools = Combined(ArxivTools(Canned()), FakeTools())
    names = [t.name for t in tools.list()]
    assert names[:2] == ["arxiv_search", "arxiv_read"] and "doc_read" in names
    e = Engine(MemoryStore(), tools=tools, clock=FixedClock())
    e.start("ml", "Sparse attention", "Cheaper sparse attention.", profile="ml-research")
    a = e.next_task("ml")
    assert a is not None
    e.call_tool("ml", a.task_id, "arxiv_search", {"query": "Cheaper sparse attention."})
    out = e.submit_result(
        "ml",
        TaskResult.model_validate(
            {
                "task_id": a.task_id,
                "status": "done",
                "summary": "s",
                "reason": "r",
                "findings": [
                    {
                        "claim": "Sparse attention can be cheap.",
                        "cites": ["arxiv:2401.12345"],
                        "confidence": "med",
                    }
                ],
            }
        ),
    )
    assert out.state.value == "merged" and out.findings == ["f1"]

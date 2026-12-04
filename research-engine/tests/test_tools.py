"""Ready-made tools: arXiv (with a canned answer, no network) and combining tool sets."""

from research_engine.contracts import TaskAssignment, TaskResult, ToolResult
from research_engine.engine import Engine
from research_engine.store import MemoryStore
from research_engine.testing import FakeTools, FixedClock
from research_engine.tools import ArxivTools, Combined
from research_engine.tools.backoff import Backoff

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


def test_search_lists_papers_without_making_them_citable() -> None:
    fetch = Canned()
    r = ArxivTools(fetch).call("arxiv_search", {"query": "sparse attention"})
    assert r.ok and r.source_ids == []
    assert r.listed_ids == ["arxiv:2401.12345", "arxiv:hep-th:9901001"]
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

    waits: list[float] = []
    r = ArxivTools(down, sleep=waits.append).call("arxiv_search", {"query": "x"})
    assert not r.ok and "TimeoutError" in (r.error or "")
    assert len(waits) == 4  # tried again with backoff before giving up
    assert not ArxivTools(down).call("arxiv_search", {"query": " "}).ok


def test_combined_tools_reach_each_part_and_a_read_paper_passes_the_check() -> None:
    tools = Combined(ArxivTools(Canned()), FakeTools())
    names = [t.name for t in tools.list()]
    assert names[:2] == ["arxiv_search", "arxiv_read"] and "doc_read" in names
    e = Engine(MemoryStore(), tools=tools, clock=FixedClock())
    e.start("ml", "Sparse attention", "Cheaper sparse attention.", profile="ml-research")
    a = e.next_task("ml")
    assert a is not None
    e.call_tool("ml", a.task_id, "arxiv_search", {"query": "Cheaper sparse attention."})
    e.call_tool("ml", a.task_id, "arxiv_read", {"id": "arxiv:2401.12345"})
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


def _searched_only() -> tuple[Engine, TaskAssignment]:
    e = Engine(MemoryStore(), tools=Combined(ArxivTools(Canned())), clock=FixedClock())
    e.start("ml", "Sparse attention", "Cheaper sparse attention.", profile="ml-research")
    a = e.next_task("ml")
    assert a is not None
    e.call_tool("ml", a.task_id, "arxiv_search", {"query": "Cheaper sparse attention."})
    return e, a


def _with(a: TaskAssignment, cites: list[str], search_results: list[str]) -> TaskResult:
    return TaskResult.model_validate(
        {
            "task_id": a.task_id,
            "status": "done",
            "summary": "s",
            "reason": "r",
            "proposals": [{"title": "A one", "question": "a?", "why": "w"}],
            "findings": [
                {
                    "claim": "Sparse attention can be cheap.",
                    "cites": cites,
                    "confidence": "med",
                    "search_results": search_results,
                }
            ],
        }
    )


def test_a_paper_only_listed_is_named_as_such_by_the_check() -> None:
    e, a = _searched_only()
    problems = e.check_result("ml", _with(a, ["arxiv:2401.12345"], []))
    assert any("only seen in a search listing" in p and "search_results" in p for p in problems)
    assert not any("Unverified cite" in p for p in problems)


def test_a_listed_paper_is_kept_as_a_search_result_beside_a_read_one() -> None:
    e, a = _searched_only()
    read = ToolResult(ok=True, content="the paper", source_ids=["arxiv:hep-th:9901001"])
    e.record_tool("ml", a.task_id, "arxiv_read", {"id": "arxiv:hep-th:9901001"}, read)
    out = e.submit_result("ml", _with(a, ["arxiv:hep-th:9901001", "arxiv:2401.12345"], []))
    (fid,) = out.findings
    f = e.book("ml").state.findings[fid][1]
    assert f.cites == ["arxiv:hep-th:9901001"] and f.search_results == ["arxiv:2401.12345"]


def test_a_finding_backed_only_by_search_listings_is_not_kept() -> None:
    e, a = _searched_only()
    out = e.submit_result("ml", _with(a, ["arxiv:2401.12345"], []))
    assert out.findings == []


def test_search_results_must_have_been_seen() -> None:
    e, a = _searched_only()
    e.call_tool("ml", a.task_id, "arxiv_read", {"id": "arxiv:2401.12345"})
    problems = e.check_result("ml", _with(a, ["arxiv:2401.12345"], ["arxiv:9999.99999"]))
    assert any("search_results names arxiv:9999.99999" in p for p in problems)


# ---- backoff --------------------------------------------------------------------------------------


def _http(code: int, after: str | None = None) -> Exception:
    import email.message
    import urllib.error

    h = email.message.Message()
    if after:
        h["Retry-After"] = after
    return urllib.error.HTTPError("https://export.arxiv.org", code, "x", h, None)


class Flaky:
    """Fails with the given errors first, then answers."""

    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)
        self.calls = 0

    def __call__(self, url: str) -> str:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return Canned()(url)


def test_a_rate_limit_is_retried_with_waits_that_double() -> None:
    waits: list[float] = []
    fetch = Flaky(_http(429), _http(429), TimeoutError("slow"))
    tools = ArxivTools(fetch, backoff=Backoff(jitter=0.0), sleep=waits.append)
    r = tools.call("arxiv_search", {"query": "kv cache"})
    assert r.ok and fetch.calls == 4
    assert waits == [3.0, 6.0, 12.0]


def test_retry_after_wins_when_it_is_longer() -> None:
    waits: list[float] = []
    tools = ArxivTools(Flaky(_http(503, "40")), backoff=Backoff(jitter=0.0), sleep=waits.append)
    assert tools.call("arxiv_read", {"id": "arxiv:2401.12345"}).ok
    assert waits == [40.0]


def test_a_bad_request_is_not_retried() -> None:
    waits: list[float] = []
    fetch = Flaky(_http(400))
    r = ArxivTools(fetch, sleep=waits.append).call("arxiv_search", {"query": "x"})
    assert not r.ok and fetch.calls == 1 and waits == []
    assert r.error and "HTTP Error 400" in r.error


def test_giving_up_says_how_often_and_suggests_another_source() -> None:
    waits: list[float] = []
    fetch = Flaky(*[_http(429)] * 10)
    tools = ArxivTools(fetch, backoff=Backoff(tries=3, jitter=0.0), sleep=waits.append)
    r = tools.call("arxiv_search", {"query": "x"})
    assert not r.ok and fetch.calls == 3 and waits == [3.0, 6.0]
    assert r.error and "tried 3 times over 9 s" in r.error and "another source tool" in r.error


def test_waits_are_capped_and_jittered() -> None:
    from research_engine.tools.backoff import call_with_backoff

    waits: list[float] = []
    fetch = Flaky(*[_http(429)] * 5)
    call_with_backoff(
        lambda: fetch("u"),
        Backoff(tries=6, cap=10.0, jitter=0.5),
        sleep=waits.append,
        rand=lambda: 1.0,
    )
    assert waits == [4.5, 9.0, 15.0, 15.0, 15.0]  # 3, 6, then the 10 s cap, each stretched 50%

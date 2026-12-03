import json
import socket
import threading
import urllib.request

import pytest

from research_engine.book import fold
from research_engine.contracts import Signal
from research_engine.demo import build
from research_engine.server import serve
from research_engine.store import MemoryStore
from research_engine.views import canvas, line, node_detail, pages, shelf_card, story


@pytest.fixture(scope="module")
def demo():  # type: ignore[no-untyped-def]
    store = MemoryStore()
    return build(store), store


def test_every_entry_reads_as_a_sentence(demo) -> None:  # type: ignore[no-untyped-def]
    e, store = demo
    for root in store.roots():
        entries = store.read(root)
        st = fold(root, entries)
        for x in entries:
            ln = line(x, st)
            assert ln["text"] and ln["text"][0].isupper() or ln["text"].startswith("[["), ln
            assert ln["mark"] in {"ok", "bad", "wait", "run", "signal", "skip", "plain"}


def test_pages_are_one_per_run_after_a_start_page(demo) -> None:  # type: ignore[no-untyped-def]
    e, store = demo
    ps = pages(store.read("redcap"))
    assert ps[0]["title"] == "Started"
    assert ps[1]["title"] == "Day 1 · 26 Nov" and all(p["title"].startswith("Day ") for p in ps[1:])
    assert ps[-1]["open"] and ps[-1]["cost"].endswith("so far")
    assert sum(len(p["lines"]) for p in ps) == len(store.read("redcap"))


def test_canvas_replays_any_entry(demo) -> None:  # type: ignore[no-untyped-def]
    e, store = demo
    entries = store.read("redcap")
    now = canvas(entries, e.cfg)
    assert now["running"] and any(n["now"] for n in now["nodes"])
    early = canvas(entries, e.cfg, at=1)
    assert [n["kind"] for n in early["nodes"]] == ["root"] and early["running"] == []


def test_shelf_and_node_detail(demo) -> None:  # type: ignore[no-untyped-def]
    e, store = demo
    cards = {r: shelf_card(store.read(r), e.cfg) for r in store.roots()}
    assert cards["redcap"]["running"] and cards["redcap"]["ideas"] >= 1
    assert len(cards) == 5 and all(c["nodes"] >= 3 for c in cards.values())
    root, failed = next(
        (r, n)
        for r in store.roots()
        for n in canvas(store.read(r), e.cfg)["nodes"]
        if n["colour"] == "red"
    )
    d = node_detail(store.read(root), e.cfg, failed["id"])
    assert d["prompt"].startswith("## Role") and d["replies"] and d["tools"]
    assert d["card"]["reason"].startswith(("Blocked:", "Unverified cite", "Reply could not"))


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_story_reads_as_research(demo) -> None:  # type: ignore[no-untyped-def]
    e, store = demo
    for root in store.roots():
        s = story(store.read(root), e.cfg)
        assert s["threads"], root
        live = {t["title"].lower() for t in s["threads"]} | {
            p["title"].lower() for t in s["threads"] for p in t["probes"]
        }
        # "Already tried" lists only proposals that never made it in some other way.
        assert not live & {t.lower() for t in s["tried"]}
        for t in [*s["threads"], *s["dead"]]:
            assert t["verdict"]["ink"] in {"green", "red", "blue"}
            keys = [(b["what"], b["because"]) for b in t["blockers"]]
            assert len(keys) == len(set(keys)), "a repeated blocker is counted, not listed twice"
        assert all(i["score"] >= e.cfg.score_bar for i in s["ideas"])


def test_a_repeated_blocker_is_counted_once() -> None:
    from helpers import new_book, propose
    from research_engine.config import EngineConfig
    from research_engine.contracts import Blocker, BlockerAdded

    book = new_book()
    propose(book, "t1", "redcap", title="NTN timing")
    for i in range(3):
        book.append(
            BlockerAdded(
                blocker_id=f"b{i}",
                blocker=Blocker(
                    what_fails="NTN timing",
                    because="No ephemeris.",
                    try_domains=[["radar", "sensing", "radar"][i]],
                ),
            ),
            node_id="t1",
        )
    t = story(book.entries(), EngineConfig())["threads"][0]
    assert t["blockers"] == [
        {
            "what": "NTN timing",
            "because": "No ephemeris.",
            "tried": ["radar", "sensing"],
            "times": 3,
        }
    ]


def test_server_serves_the_viewer_the_api_and_live_events() -> None:
    store = MemoryStore()
    e = build(store)
    port = _free_port()
    httpd = serve(e, port)
    base = f"http://127.0.0.1:{port}"
    try:
        html = urllib.request.urlopen(base + "/").read().decode()
        assert "<title>Research</title>" in html and "#FFFFFF" not in html.upper().replace(
            "#FFFFFF00", ""
        )
        docs = urllib.request.urlopen(base + "/docs").read().decode()
        assert "Three ways to plug in" in docs
        books = json.loads(urllib.request.urlopen(base + "/api/books").read())
        assert {b["id"] for b in books} == {
            "redcap",
            "ambient-iot",
            "beam-ml",
            "ntn-handover",
            "isac-paging",
        }
        c = json.loads(urllib.request.urlopen(base + "/api/books/redcap?at=5").read())
        assert c["seq"] == 5
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(base + "/api/books/nope")
        assert err.value.code == 404
        s = json.loads(urllib.request.urlopen(base + "/api/books/redcap/story").read())
        assert s["title"] == "Lower UE power in RedCap paging" and s["threads"]
        css = urllib.request.urlopen(base + "/fonts/fonts.css")
        assert css.headers["Content-Type"].startswith("text/css")
        assert "http" not in css.read().decode(), (
            "fonts are bundled; the viewer loads nothing from outside"
        )
        for name in ("caveat", "newsreader", "newsreader-italic"):
            font = urllib.request.urlopen(f"{base}/fonts/{name}.woff2")
            assert font.headers["Content-Type"] == "font/woff2" and font.read(4) == b"wOF2"
        for bad in ("/fonts/..%2Fserver.py", "/fonts/../server.py", "/fonts/x.py"):
            with pytest.raises(urllib.error.HTTPError) as err:
                urllib.request.urlopen(base + bad)
            assert err.value.code == 404
        req = urllib.request.Request(base + "/api/books/redcap/run", method="POST")
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(req)
        assert err.value.code == 409  # the demo has no model

        got: list[dict] = []  # type: ignore[type-arg]

        def listen() -> None:
            with urllib.request.urlopen(base + "/api/events", timeout=5) as r:
                for raw in r:
                    s = raw.decode().strip()
                    if s.startswith("data:"):
                        got.append(json.loads(s[5:]))
                        return

        t = threading.Thread(target=listen, daemon=True)
        t.start()
        import time

        time.sleep(0.3)
        e.signal(
            "ambient-iot",
            Signal(
                signal_id="s9", source="tdoc", doc_id="R1-9", title="news", published="2026-12-03"
            ),
        )
        t.join(timeout=5)
        assert got and got[0]["root_id"] == "ambient-iot" and got[0]["kind"] == "signal.received"
    finally:
        httpd.shutdown()


def test_server_answers_only_this_computers_own_pages_and_runs_through_the_harness() -> None:
    import urllib.error

    store = MemoryStore()
    e = build(store)
    e.model = object()  # type: ignore[assignment]  # any model: Run now is allowed
    runs: list[str] = []
    port = _free_port()
    httpd = serve(e, port, on_run=runs.append)
    base = f"http://127.0.0.1:{port}"

    def status(path: str, method: str = "GET", **headers: str) -> int:
        req = urllib.request.Request(base + path, method=method, headers=headers)
        try:
            return int(urllib.request.urlopen(req).status)
        except urllib.error.HTTPError as err:
            return int(err.code)

    try:
        assert status("/api/books") == 200
        assert status("/api/books", Host="evil.example:80") == 403  # DNS rebinding
        assert status("/api/books", Origin="https://evil.example") == 403  # another site
        assert status("/api/books/redcap/run", "POST", Origin="https://evil.example") == 403
        assert runs == []
        assert status("/api/books/redcap/run", "POST", Origin=f"http://localhost:{port}") == 202
        assert runs == ["redcap"]
    finally:
        httpd.shutdown()

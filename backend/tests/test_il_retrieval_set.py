"""Intelligence layer, step 1: the retrieval set loads, and today's score is the bar to beat."""

from il_retrieval import SET, score, shared_words

TODAY = 0.73  # shared words, stop words included (2026-12-12); recall (step 7) must not score lower


def test_the_set_is_well_formed() -> None:
    ids = {row["id"] for row in SET["rows"]}
    assert len(ids) == len(SET["rows"]) and len(SET["cases"]) >= 30
    assert all(set(case["expect"]) <= ids for case in SET["cases"])
    assert {row["status"] for row in SET["rows"]} <= {"active", "proposed", "declined"}


def test_todays_keyword_ranking_scores_this() -> None:
    today, missed = score(shared_words)
    assert round(today, 2) == TODAY, (today, missed)

from pathlib import Path


def test_the_second_instance_allows_both_its_addresses_on_both_servers() -> None:
    lines = (Path(__file__).parents[2] / "Makefile").read_text().splitlines()
    origins = next(line for line in lines if line.startswith("TEST_ORIGINS :="))
    assert "http://127.0.0.1:4001" in origins and "http://localhost:4001" in origins
    for target in ("test-backend:", "test-serve:"):
        assert "$(TEST_ORIGINS)" in lines[lines.index(target) + 1]

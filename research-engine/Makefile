.PHONY: setup check test schemas demo

# The viewer with demo books, at http://127.0.0.1:4200/ (fake tools, scripted replies, no model).
demo:
	uv run research-engine serve --demo --port 4200

setup:
	uv sync

# Everything CI runs. No network, no model.
check:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	uv run pytest -q

test:
	uv run pytest -q

# Regenerate schemas/*.json from the Pydantic contracts. A test fails if they are stale.
schemas:
	uv run python -m research_engine.schemas

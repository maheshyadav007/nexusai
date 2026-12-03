# research-engine

A research engine you can plug into any agent harness. Each piece of research is a bounded tree
of threads (root → thread → probe). Everything that happens is written to one append-only,
hash-chained research book. Spending is held to a daily budget.

The model is a function from text to text. The engine does the rest: the tree, the book, the
budget, the prompts, parsing and checks. So the harness can be proven correct with scripted
replies before any real model is plugged in.

- Plan: [docs/PLAN.md](docs/PLAN.md)
- Viewer mockup (Shelf → Canvas → Book): [docs/mockup/index.html](docs/mockup/index.html)
- Contracts as JSON Schema, for harnesses in any language: [schemas/](schemas/)

```sh
make setup     # uv sync
make check     # ruff format + lint, mypy --strict, pytest (no network, no model)
make schemas   # regenerate schemas/ after changing a contract
make demo      # the viewer with demo books at http://127.0.0.1:4200/ (no model needed)
```

Screens from the live viewer are in [docs/screens/](docs/screens/).

The package imports no harness. A test fails if it ever does.

# research-engine

A research engine any agent harness can plug into. You give it an idea. It grows a bounded tree of
research threads (root → thread → probe), and it keeps every step in one append-only,
hash-chained research book. It spends no more than a daily budget, and it shows everything on a
canvas you can replay.

The model is a function from text to text. The engine does everything else: the tree, the book,
the budget, the prompts, parsing and checks. That means you can prove a harness correct with
scripted replies before you plug in any real model.

**Full docs:** run the viewer and open <http://127.0.0.1:4200/docs>, or open
[`src/research_engine/viewer/docs.html`](src/research_engine/viewer/docs.html) directly.

## Start the UI and the backend

They are one process. A small server (Python standard library only) serves both the viewer and its
read API on `127.0.0.1`.

You need [`uv`](https://docs.astral.sh/uv/) and Python 3.12 or newer. From this folder:

```sh
make setup
```

```sh
make demo
```

Then open <http://127.0.0.1:4200/>. `make demo` fills an in-memory store with five demo books.
They are grown over 3 to 8 days through the real engine, using fake 3GPP tools and a stand-in
model. One of them is left mid-run.

The same server has other options:

```sh
uv run research-engine serve --demo --messy 3     # also add 3 books from an unreliable model
```

```sh
uv run research-engine serve --db books.db        # your own books, from a SQLite file
```

```sh
uv run research-engine serve --port 4300          # another port
```

In the NexusAI repo, `.claude/launch.json` also has a `research-engine-demo` entry that starts the
same demo.

### What you see

- **Shelf.** One card per book. The cover is the book's own tree in miniature: green is
  promising, red failed or blocked, amber running, and hollow waiting.
- **Canvas.** Pan, zoom and fit. Click a node to see its Task, the exact Input prompt, the
  model's Output with every check, its Tools calls and its Score.
- **Book.** One page per run. Every line comes from one ledger entry. Stepping back with Prev,
  the slider or ← replays the canvas as it was. Updates arrive live over SSE, with no polling.

## Plug it into your harness

```python
from research_engine import SqliteStore
from research_engine.engine import Engine

engine = Engine(SqliteStore("books.db"), tools=your_mcp_tools)  # MCP-shaped: list() and call()
engine.start("redcap", "Lower UE power in RedCap paging", "Find patentable ways ...")

task = engine.next_task("redcap")  # TaskAssignment, exact prompt in task.prompt
# ... your agent does the work with its own model; tool calls go through
#     engine.call_tool(...) or engine.check_tool(...) + engine.record_tool(...)
engine.submit_result("redcap", result)  # TaskResult: checked, then merged into the book
```

That is the **pull** driver: your agent does the thinking. In **push** mode the engine runs alone,
calling any `Model` with `complete(prompt) -> Completion`, through `engine.tick(root_id)` from your
scheduler. Several agents can work one book at once, each in a fresh session
(`max_parallel`, `next_task(root, session=...)`), and a stronger model can fire several tools in
one turn (`max_parallel_tools`, `call_tools`). Every message is a strict, versioned Pydantic model, and [`schemas/`](schemas/) holds
JSON Schema for harnesses in other languages. The docs cover tool roles, the `external` flag,
signals, live listeners, configuration and the HTTP API.

## Develop

```sh
make check     # ruff format + lint, mypy --strict, all tests. No network, no model.
make test      # tests only
make schemas   # regenerate schemas/ after changing a contract
```

The suite proves the harness without a model:

- golden prompts and a prompt lint
- a table of 49 model replies, each with its exact error
- whole-run scenarios with both drivers
- 120 random-model books whose rules hold after every run
- a crash at each of 82 writes, then a restart that ends in the same research

The code samples in the docs run as tests too.

The package imports no harness, and a test fails if it ever does. The plan and the approved
mockup are in [`docs/`](docs/). Screens of the live viewer are in [`docs/screens/`](docs/screens/).

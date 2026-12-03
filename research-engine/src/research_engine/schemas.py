"""Export every top-level contract as JSON Schema, so harnesses in any language can build and
check the messages. Run `make schemas`; a test fails when `schemas/` is out of date.
"""

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, TypeAdapter

from research_engine.contracts import (
    Decision,
    LedgerEntry,
    Signal,
    TaskAssignment,
    TaskResult,
    ToolResult,
    ToolSpec,
)

EXPORTED: dict[str, Any] = {
    "TaskAssignment": TaskAssignment,
    "TaskResult": TaskResult,
    "Decision": Decision,
    "ToolSpec": ToolSpec,
    "ToolResult": ToolResult,
    "Signal": Signal,
    "LedgerEntry": LedgerEntry,
}

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schemas"


def schema_of(model: Any) -> dict[str, Any]:
    if isinstance(model, type) and issubclass(model, BaseModel):
        return model.model_json_schema()
    return TypeAdapter(model).json_schema()


def render(name: str) -> str:
    schema = schema_of(EXPORTED[name])
    schema["$id"] = f"research-engine/{name}@1"
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_all(directory: Path = SCHEMA_DIR) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for name in EXPORTED:
        path = directory / f"{name}.schema.json"
        path.write_text(render(name), encoding="utf-8")
        written.append(path)
    return written


if __name__ == "__main__":
    for p in write_all():
        print(p)

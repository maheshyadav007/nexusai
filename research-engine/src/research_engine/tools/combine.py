"""Several `Tools` as one, so a harness can hand the engine arXiv, web search and its own MCP
tools together."""

from typing import Any

from research_engine.contracts import ToolResult, ToolSpec
from research_engine.ports import Tools


class Combined:
    def __init__(self, *parts: Tools) -> None:
        self.parts = parts

    def list(self) -> list[ToolSpec]:
        seen: dict[str, ToolSpec] = {}
        for part in self.parts:
            for spec in part.list():
                seen.setdefault(spec.name, spec)  # the first one with a name wins
        return list(seen.values())

    def call(self, name: str, args: dict[str, Any]) -> ToolResult:
        for part in self.parts:
            if any(s.name == name for s in part.list()):
                return part.call(name, args)
        return ToolResult(ok=False, error=f"No tool {name!r}.")

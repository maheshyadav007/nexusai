"""The NexusAI guide, as the person reads it on Help and guide: the same pages the agents read."""

from __future__ import annotations

import re

from nexusai.contracts.agent import Guide, GuidePage
from nexusai.kernel.module import Context
from nexusai.modules.agent import cards, plugins

SKILL = "nexusai-guide"
# The pages in the order the guide's own index lists them.
LISTED = re.compile(r"^- `(pages/[a-z0-9-]+\.md)`", re.M)
FRONT = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def _front(text: str) -> tuple[dict[str, str], str]:
    match = FRONT.match(text)
    if match is None:
        return {}, text
    fields = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        if value:
            fields[key.strip()] = value.strip()
    return fields, text[match.end() :]


def pages(ctx: Context) -> Guide:
    folder = next((entry for entry in plugins.skill_folders() if entry.name == SKILL), None)
    if folder is None:
        return Guide(pages=[])
    index = folder.joinpath("SKILL.md").read_text("utf-8")
    found = []
    for path in LISTED.findall(index):
        fields, body = _front(folder.joinpath(*path.split("/")).read_text("utf-8"))
        # Written for the agents, with their names as placeholders; the person sees the names.
        text = cards.fill(ctx.bus.db, body.strip(), "session")
        description = cards.fill(ctx.bus.db, fields.get("description", ""), "session")
        found.append(
            GuidePage(
                path=path, title=fields.get("title", path), description=description, text=text
            )
        )
    return Guide(pages=found)

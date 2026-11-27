"""Dependency versions are pinned exactly (CLAUDE.md), in the manifests as well as the locks, so
an upgrade is always a deliberate change and never arrives on its own."""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXACT_NPM = re.compile(r"^\d+\.\d+\.\d+(?:[-+][\w.]+)?$")


def test_python_dependencies_are_pinned_exactly() -> None:
    project = tomllib.loads((ROOT / "backend" / "pyproject.toml").read_text("utf-8"))
    groups = project.get("dependency-groups", {})
    specs = [*project["project"]["dependencies"], *(s for g in groups.values() for s in g)]
    loose = [spec for spec in specs if isinstance(spec, str) and "==" not in spec]
    assert not loose, f"Pin these with ==: {loose}"


def test_node_dependencies_are_pinned_exactly() -> None:
    loose = []
    for folder in ("frontend", "desktop"):
        manifest = json.loads((ROOT / folder / "package.json").read_text("utf-8"))
        for section in ("dependencies", "devDependencies", "optionalDependencies"):
            for name, spec in manifest.get(section, {}).items():
                if not EXACT_NPM.match(spec):
                    loose.append(f"{folder}: {name} {spec}")
    assert not loose, f"Pin these to an exact version: {loose}"

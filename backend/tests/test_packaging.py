"""The evals stay out of the app: the installer gets the backend as a wheel of src/nexusai only."""

import re
import tomllib
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def test_the_wheel_holds_no_evals() -> None:
    config = tomllib.loads((BACKEND / "pyproject.toml").read_text())
    assert config["tool"]["hatch"]["build"]["targets"]["wheel"] == {"packages": ["src/nexusai"]}
    source = BACKEND / "src" / "nexusai"
    assert not [p for p in source.rglob("*") if p.is_dir() and p.name in {"evals", "workbench"}]
    imports = re.compile(r"^\s*(?:from|import) +(?:evals|workbench)\b", re.M)
    assert not [p.name for p in source.rglob("*.py") if imports.search(p.read_text())]

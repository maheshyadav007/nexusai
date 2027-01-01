"""Isolated application worker. Its input file is outside the agent's permitted Home."""

import json
import sys
from pathlib import Path


def main() -> None:
    request_path, output_path = map(Path, sys.argv[1:3])
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
    from .cli import fingerprint
    from .runtime import execute
    from .schema import Scenario

    data = json.loads(request_path.read_text())
    case = Scenario.model_validate(data.pop("scenario"))
    for key in ("secrets", "agent_state"):
        if data.get(key):
            data[key] = Path(data[key])
    before = fingerprint()
    trial = execute(case, output_path.parent / "world", **data)
    trial.provenance = {"worker_start": before, "worker_end": fingerprint()}
    if trial.provenance["worker_end"]["code_digest"] != before["code_digest"]:
        trial.status, trial.error_type = "error", "CodeChangedDuringTrial"
        trial.error = (
            "Application/evaluator code changed during this trial; exclude from comparable scores."
        )
    temporary = output_path.with_suffix(".tmp")
    temporary.write_text(trial.model_dump_json(indent=2) + "\n")
    temporary.replace(output_path)


if __name__ == "__main__":
    main()

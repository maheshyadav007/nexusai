# ruff: noqa: E501
"""Resume missing trials into a NEW continuation directory; never overwrite prior evidence."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from workbench.catalog import catalog, world_catalog
from workbench.cli import BACKEND, fingerprint, save
from workbench.report import write_report
from workbench.schema import Run, Trial


def plan(run: Run, retry_errors: bool = False) -> list[tuple[str, str, int]]:
    done = {
        (t.scenario, t.arm, t.repeat)
        for t in run.trials
        if not retry_errors or t.status not in {"error", "budget_exhausted"}
    }
    return [
        (c, a, r)
        for r in range(run.repeat)
        for c in run.planned
        for a in run.arms
        if (c, a, r) not in done
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--secrets", type=Path, help="Explicit test sign-in for live continuation")
    parser.add_argument(
        "--retry-errors",
        action="store_true",
        help="Keep originals, retry only error/budget trials; never retry scored failures",
    )
    args = parser.parse_args()
    source = args.run.resolve()
    run = Run.model_validate_json(source.read_text())
    processes = subprocess.check_output(["ps", "-axo", "command"], text=True)
    if any(
        str(source.parent) in line
        and ("-m workbench.worker " in line or "workbench_cli.py run " in line)
        for line in processes.splitlines()
    ):
        raise SystemExit("Original run is still active; wait for it to stop before resuming")
    if fingerprint()["code_digest"] != run.provenance.get("code_digest"):
        raise SystemExit(
            "Code/prompt/skill fingerprint changed; restore the evaluated snapshot or start a new comparison run"
        )
    bank = world_catalog() if all(c.startswith("world/") for c in run.planned) else catalog()
    chosen = [c for c in bank if c.id in run.planned]
    digest = hashlib.sha256(
        json.dumps([c.model_dump(mode="json") for c in chosen], sort_keys=True).encode()
    ).hexdigest()
    if digest != run.provenance.get("selected_case_digest"):
        raise SystemExit("Selected scenario definitions changed; cannot resume comparably")
    if run.provenance.get("total_token_budget", 0):
        raise SystemExit(
            "This continuation helper supports uncapped runs only; do not reset a prior token budget"
        )
    if run.mode == "live" and not args.secrets:
        raise SystemExit("Live continuation requires --secrets")
    if args.out.exists():
        raise SystemExit("Use a new continuation directory")
    args.out.mkdir(parents=True)
    templates = list((source.parent / "trials").glob("*/request.json"))
    if not templates:
        original = run.provenance.get("continuation_from")
        if original:
            templates = list((Path(original).parent / "trials").glob("*/request.json"))
    if not templates:
        raise SystemExit(
            "No saved request configuration; cannot reconstruct the execution settings"
        )
    template = json.loads(templates[0].read_text())
    # Recover a worker that finished just before its parent was interrupted.
    known = {(t.scenario, t.arm, t.repeat) for t in run.trials}
    for path in sorted((source.parent / "trials").glob("*/trial.json")):
        t = Trial.model_validate_json(path.read_text())
        key = (t.scenario, t.arm, t.repeat)
        if key not in known:
            run.trials.append(t)
            known.add(key)
    todo = plan(run, args.retry_errors)
    run.id += "-continued"
    run.provenance["continuation_from"] = str(source)
    run.provenance["prior_attempts"] = [
        t.model_dump(mode="json")
        for t in run.trials
        if args.retry_errors and t.status in {"error", "budget_exhausted"}
    ]
    run.stopped = None
    manifest = args.out / "run.json"
    save(run, manifest)
    cases = {c.id: c for c in chosen}
    env = {**os.environ, "PYTHONPATH": str(BACKEND / "evals") + os.pathsep + str(BACKEND / "tests")}
    for cid, arm, repeat in todo:
        folder = args.out / "trials" / f"{cid.replace('/', '-')}-{arm}-{repeat}"
        folder.mkdir(parents=True)
        request = {
            **template,
            "scenario": cases[cid].model_dump(mode="json"),
            "arm": arm,
            "repeat": repeat,
            "secrets": str(args.secrets.resolve()) if args.secrets else None,
        }
        path = folder / "request.json"
        path.write_text(json.dumps(request))
        with (folder / "worker.log").open("w") as log:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "workbench.worker",
                    str(path.resolve()),
                    str((folder / "trial.json").resolve()),
                ],
                cwd=BACKEND,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        if result.returncode:
            run.stopped = "Continuation worker failed; inspect worker.log; remaining trials preserved as unattempted"
            save(run, manifest)
            break
        trial = Trial.model_validate_json((folder / "trial.json").read_text())
        run.trials = [
            t for t in run.trials if (t.scenario, t.arm, t.repeat) != (cid, arm, repeat)
        ] + [trial]
        print(trial.status, cid, arm, repeat, flush=True)
        if trial.error_type in {"ModelRateLimited", "ModelSignInRequired"}:
            run.stopped = "Provider unavailable; resume later from this continuation manifest"
        save(run, manifest)
        if run.stopped:
            break
    write_report([run], args.out / "report")
    print(manifest.resolve())


if __name__ == "__main__":
    main()

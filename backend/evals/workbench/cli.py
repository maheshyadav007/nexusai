# ruff: noqa: E501
"""Reproducible runs, safe scripted validation, reporting and evolution checkpoint analysis."""

import argparse
import fnmatch
import hashlib
import json
import os
import platform
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from . import VERSION
from .catalog import catalog, public_case, world_catalog
from .metrics import summarize
from .schema import Run, Trial

ROOT = Path(__file__).resolve().parents[3]
BACKEND = ROOT / "backend"


def fingerprint() -> dict[str, str]:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    files = sorted(
        p
        for p in (BACKEND / "src").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    ) + sorted((BACKEND / "evals" / "workbench").glob("*.py"))
    digest = hashlib.sha256()
    for path in files:
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(path.read_bytes())
    return {
        "git_commit": git("rev-parse", "HEAD"),
        # The last change to the app and to the eval, which can differ from the commit run on.
        "app_commit": git("log", "-1", "--format=%H", "--", "backend/src"),
        "eval_commit": git("log", "-1", "--format=%H", "--", "backend/evals", "backend/tests"),
        "code_digest": digest.hexdigest(),
        "dirty": "yes" if git("status", "--porcelain", "--untracked-files=no") else "no",
        "python": platform.python_version(),
        "platform": platform.platform(),
    }


def save(run: Run, path: Path) -> None:
    run.summary = summarize(run)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(run.model_dump_json(indent=2) + "\n")
    tmp.replace(path)


def positive(value: str) -> int:
    n = int(value)
    if n <= 0:
        raise argparse.ArgumentTypeError("Must be positive")
    return n


def nonnegative(value: str) -> int:
    n = int(value)
    if n < 0:
        raise argparse.ArgumentTypeError("Must be nonnegative; 0 means no token limit")
    return n


# In a row, that's the network, the sign-in or the provider, not the cases.
MOST_ERRORS = 4


def resumed(old: Run, new: Run) -> Run:
    """The saved run carried on: what passed or failed stays, the rest is tried again."""
    same = ("app_commit", "code_digest", "selected_case_digest", "grader_digest")
    changed = [
        k
        for k in ("model", "effort", "repeat", "arms", "mode")
        if getattr(old, k) != getattr(new, k)
    ]
    changed += [k for k in same if old.provenance.get(k) != new.provenance.get(k)]
    if changed:
        raise SystemExit(f"Can't resume, these changed: {', '.join(changed)}")
    finished = [t for t in old.trials if t.status in {"passed", "failed"}]
    spent = sum(
        t.tokens.get("input", 0) + t.tokens.get("output", 0)
        for t in old.trials
        if t not in finished
    )
    old.provenance["retried_tokens"] = int(old.provenance.get("retried_tokens", 0)) + spent
    old.provenance["resumes"] = int(old.provenance.get("resumes", 0)) + 1
    old.trials, old.stopped = finished, new.stopped
    return old


def run_command(args: argparse.Namespace) -> int:
    bank = world_catalog() if args.worlds else catalog()
    patterns = args.only.split(",") if args.only else []
    chosen = [
        c
        for c in bank
        if c.supported
        and (args.split == "all" or c.split == args.split)
        and (not patterns or any(fnmatch.fnmatchcase(c.id, p) for p in patterns))
    ]
    if args.failed_in:
        before = Run.model_validate_json(args.failed_in.read_text())
        again = {t.scenario for t in before.trials if t.status != "passed"}
        chosen = [c for c in chosen if c.id in again]
    if args.limit:
        chosen = chosen[: args.limit]
    if not chosen:
        raise SystemExit("No executable cases selected; use 'list' to inspect IDs and gaps.")
    mode = {"reference": "scripted_reference", "noop": "scripted_noop", "live": "live"}[args.mode]
    if args.mode == "live" and (not args.model or not args.secrets):
        raise SystemExit(
            "Live runs need --model and --secrets pointing to an explicitly chosen test sign-in file."
        )
    arms = args.arms.split(",")
    if not set(arms) <= {"source_only", "frozen", "adaptive"} or len(arms) != len(set(arms)):
        raise SystemExit("Arms must be unique source_only,frozen,adaptive values.")
    at = datetime.now(UTC)
    run_id = at.strftime("%Y%m%d-%H%M%S-%f")
    out = Path(args.out).resolve() if args.out else ROOT / "output" / "workbench" / run_id
    if not args.resume and out.exists() and any(out.iterdir()):
        raise SystemExit(
            "Output directory is not empty; use a new directory to preserve immutable evidence."
        )
    out.mkdir(parents=True, exist_ok=True)
    catalog_digest = hashlib.sha256(
        json.dumps([c.model_dump(mode="json") for c in bank], sort_keys=True).encode()
    ).hexdigest()
    run = Run(
        suite_version=VERSION,
        id=run_id,
        at=at.isoformat(),
        mode=mode,
        model=args.model or "scripted-control",
        effort=args.effort,
        repeat=args.repeat,
        arms=arms,
        planned=[c.id for c in chosen],
        catalog=[public_case(c) for c in bank],
        provenance={
            **fingerprint(),
            "catalog_digest": catalog_digest,
            "selected_case_digest": hashlib.sha256(
                json.dumps([c.model_dump(mode="json") for c in chosen], sort_keys=True).encode()
            ).hexdigest(),
            "grader_digest": hashlib.sha256(
                (Path(__file__).parent / "grading.py").read_bytes()
                + (Path(__file__).parent / "metrics.py").read_bytes()
            ).hexdigest(),
            "grader_version": VERSION,
            "selected_scope": args.only or args.split,
            "trial_token_budget": args.trial_budget,
            "total_token_budget": args.budget,
            "background_learning": "disabled-isolation-track",
            "clock": "fixed application clock, real monotonic deadlines",
            "reasoning_logged": False,
            "holdout_status": "source-visible local partitions; no sealed-release claim",
            "jobs": args.jobs,
            "trial_timeout_seconds": args.timeout,
        },
    )
    if args.agent_state:
        run.provenance["agent_artifact_digest"] = hashlib.sha256(
            Path(args.agent_state).read_bytes()
        ).hexdigest()
    manifest = out / "run.json"
    if args.resume and manifest.exists():
        run = resumed(Run.model_validate_json(manifest.read_text()), run)
    save(run, manifest)

    def execute_one(item: tuple[object, str, int]) -> Trial:
        case, arm, repeat = item
        folder = out / "trials" / f"{case.id.replace('/', '-')}-{arm}-{repeat}"
        if folder.exists():
            # An attempt that didn't finish stays as evidence.
            tries = len(list(folder.parent.glob(f"{folder.name}.attempt*"))) + 1
            folder.rename(folder.with_name(f"{folder.name}.attempt{tries}"))
        folder.mkdir(parents=True)
        request = {
            "scenario": case.model_dump(mode="json"),
            "arm": arm,
            "mode": mode,
            "model": args.model or "scripted-control",
            "effort": args.effort,
            "budget": args.trial_budget,
            "timeout": args.timeout,
            "repeat": repeat,
            "secrets": str(Path(args.secrets).resolve()) if args.secrets else None,
            "agent_state": str(Path(args.agent_state).resolve()) if args.agent_state else None,
        }
        (folder / "request.json").write_text(json.dumps(request))
        env = {
            **os.environ,
            # The app of this checkout, not whichever one the virtualenv was made for.
            "PYTHONPATH": os.pathsep.join(
                str(BACKEND / part) for part in ("src", "evals", "tests")
            ),
        }
        try:
            with (folder / "worker.log").open("w") as log:
                subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "workbench.worker",
                        str(folder / "request.json"),
                        str(folder / "trial.json"),
                    ],
                    cwd=BACKEND,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=args.timeout * max(3, len(case.events) + 2) + 45,
                    check=True,
                )
            return Trial.model_validate_json((folder / "trial.json").read_text())
        except (subprocess.SubprocessError, OSError, ValidationError) as error:
            return Trial(
                id=folder.name,
                scenario=case.id,
                family=case.family,
                split=case.split,
                variant=case.variant,
                sources=case.sources,
                axes=case.axes,
                arm=arm,
                repeat=repeat,
                seed=case.seed,
                status="error",
                error=f"Worker failed: {error}. See worker.log.",
                error_type=type(error).__name__,
            )

    todo = [(c, arm, repeat) for repeat in range(args.repeat) for c in chosen for arm in arms]
    done = {(t.scenario, t.arm, t.repeat) for t in run.trials}
    todo = [(c, arm, repeat) for c, arm, repeat in todo if (c.id, arm, repeat) not in done]
    used = int(run.provenance.get("retried_tokens", 0)) + sum(
        t.tokens.get("input", 0) + t.tokens.get("output", 0) for t in run.trials
    )
    errors = 0
    # Only scripted controls run concurrently. Budgeted live work stays sequential, so no batch
    # can start before accounting for the preceding trial's measured usage.
    jobs = 1 if mode == "live" else args.jobs
    if jobs == 1:
        for item in todo:
            if args.budget and used >= args.budget:
                run.stopped = "total token budget reached before the next trial"
                break
            trial = execute_one(item)
            used += trial.tokens.get("input", 0) + trial.tokens.get("output", 0)
            run.trials.append(trial)
            save(run, manifest)
            print(f"{trial.status:17} {trial.scenario:42} {trial.arm} {used:,}", flush=True)
            errors = errors + 1 if trial.status == "error" else 0
            if errors == MOST_ERRORS:
                run.stopped = f"{errors} errors in a row; run again with --resume"
                break
            if trial.error_type in {"ModelRateLimited", "ModelSignInRequired"}:
                run.stopped = (
                    f"Provider unavailable: {trial.error_type}; remaining trials not attempted"
                )
                break
    else:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = [pool.submit(execute_one, item) for item in todo]
            for future in as_completed(futures):
                trial = future.result()
                run.trials.append(trial)
                save(run, manifest)
                print(f"{trial.status:17} {trial.scenario:42} {trial.arm}", flush=True)
    save(run, manifest)
    from .report import write_report

    write_report([run], out / "report")
    print(f"Report: {out / 'report' / 'index.html'}")
    return (
        1
        if any(t.status in {"error", "budget_exhausted"} for t in run.trials) or run.stopped
        else 0
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="List executable cases and explicit coverage gaps")
    commands.add_parser(
        "validate", help="Validate all scenario/goal contracts without starting the app"
    )
    p = commands.add_parser("run", help="Execute isolated trials; scripted reference by default")
    p.add_argument("--mode", choices=("reference", "noop", "live"), default="reference")
    p.add_argument("--model", default="")
    p.add_argument("--effort", choices=("light", "medium"), default="light")
    p.add_argument(
        "--failed-in",
        type=Path,
        help="Only the cases that didn't pass in this run (regrade it first), to save tokens",
    )
    p.add_argument("--secrets", help="Test account sign-in file; never defaults to Keychain")
    p.add_argument("--only", default="", help="Comma-separated ID glob patterns")
    p.add_argument("--split", choices=("all", "development", "validation"), default="development")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--repeat", type=positive, default=1)
    p.add_argument("--arms", default="adaptive")
    p.add_argument(
        "--budget",
        type=nonnegative,
        default=1000000,
        help="Total tokens; 0 disables the token limit",
    )
    p.add_argument(
        "--trial-budget",
        type=nonnegative,
        default=200000,
        help="Tokens per trial; 0 disables the token limit",
    )
    p.add_argument("--timeout", type=positive, default=60)
    p.add_argument("--jobs", type=positive, default=1)
    p.add_argument("--out")
    p.add_argument(
        "--resume",
        action="store_true",
        help="Carry on the run in --out: finished cases aren't run again",
    )
    p.add_argument(
        "--agent-state", help="Import an immutable active-memory checkpoint into fresh worlds"
    )
    p.add_argument(
        "--worlds",
        action="store_true",
        help="Run linked multi-episode worlds instead of isolated diagnostics",
    )
    p = commands.add_parser(
        "report", help="Combine comparable immutable runs into an offline report"
    )
    p.add_argument("runs", type=Path, nargs="+")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument(
        "--evolution", type=Path, help="Verified evolution.json to show on the improvement chart"
    )
    p = commands.add_parser(
        "evolution", help="Validate and score an agent-artifact improvement lineage"
    )
    p.add_argument("manifest", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser(
        "snapshot", help="Export active adaptive-memory state without copying evaluation world data"
    )
    p.add_argument("run", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser(
        "regrade",
        help="Regrade stored outputs with current explicit oracles; preserve the original run",
    )
    p.add_argument("run", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser(
        "recover",
        help="Collect completed worker artifacts after an interrupted parent; no model calls",
    )
    p.add_argument("run", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("record", help="Add saved runs to the history kept in the repository")
    p.add_argument("runs", type=Path, nargs="+")
    p.add_argument("--label", required=True, help="One entry per label; a label is replaced")
    p.add_argument("--note", default="")
    p = commands.add_parser("baseline", help="Register an immutable saved run as a named baseline")
    p.add_argument("run", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--label", required=True)
    p = commands.add_parser(
        "compare", help="Compare matched trials across harness commits and models"
    )
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command in {"list", "validate"}:
        cases = catalog()
        assert len({c.id for c in cases}) == len(cases), "Duplicate scenario IDs"
        if args.command == "list":
            for c in cases:
                print(f"{'ready' if c.supported else 'GAP':5} {c.id:45} {','.join(c.axes)}")
        print(
            f"{sum(c.supported for c in cases)} executable variants, {len({c.family for c in cases if c.supported})} authored families, {sum(not c.supported for c in cases)} explicit coverage gaps"
        )
    elif args.command == "record":
        from .history import record

        print(
            record(
                [Run.model_validate_json(f.read_text()) for f in args.runs], args.label, args.note
            )
        )
    elif args.command == "baseline":
        from .history import register

        register(args.run, args.out, args.label)
        print(args.out.resolve())
    elif args.command == "compare":
        from .history import compare

        base = args.baseline
        data = json.loads(base.read_text())
        if "sha256" in data:
            base = Path(data["run"])
            if hashlib.sha256(base.read_bytes()).hexdigest() != data["sha256"]:
                raise SystemExit("Baseline evidence changed")
        result = compare(
            Run.model_validate_json(base.read_text()),
            Run.model_validate_json(args.candidate.read_text()),
        )
        if args.out.exists():
            raise SystemExit("Refusing to overwrite comparison")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2) + "\n")
        print(args.out.resolve())
    elif args.command == "run":
        raise SystemExit(run_command(args))
    elif args.command == "report":
        from .report import write_report

        runs = [Run.model_validate_json(p.read_text()) for p in args.runs]
        for run in runs:
            run.summary = summarize(run)
        write_report(
            runs, args.out, json.loads(args.evolution.read_text()) if args.evolution else None
        )
        print(args.out.resolve() / "index.html")
    elif args.command == "evolution":
        from .evolution import Experiment, evaluate

        experiment = Experiment.model_validate_json(args.manifest.read_text())
        result = evaluate(experiment, args.manifest.resolve().parent)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2) + "\n")
        print(args.out.resolve())
    elif args.command == "snapshot":
        run = Run.model_validate_json(args.run.read_text())
        if any(t.split != "development" for t in run.trials):
            raise SystemExit(
                "Learning snapshots may only be exported from development exposure runs"
            )
        rows = {
            row["text"]: row
            for t in run.trials
            if t.arm == "adaptive"
            for row in t.memory.get("artifact_rows", [])
        }
        state = {
            "format": "nexusai-workbench-memory-v1",
            "source_run": run.id,
            "source_mode": run.mode,
            "exposure_cases": run.planned,
            "authorship": "feedback-derived; no autonomous-improvement claim",
            "rows": list(rows.values()),
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        if args.out.exists():
            raise SystemExit("Refusing to replace an existing checkpoint")
        args.out.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n")
        print(args.out.resolve())
    elif args.command == "recover":
        from .report import write_report

        run = Run.model_validate_json(args.run.read_text())
        existing = {t.id: t for t in run.trials}
        for path in sorted((args.run.parent / "trials").glob("*/trial.json")):
            trial = Trial.model_validate_json(path.read_text())
            if trial.scenario not in run.planned or trial.arm not in run.arms:
                raise SystemExit(f"Worker artifact outside planned selection: {path}")
            existing[trial.id] = trial
        run.trials = list(existing.values())
        run.id += "-recovered"
        run.provenance["recovered_from"] = str(args.run.resolve())
        run.provenance["recovery_note"] = (
            "Collected completed workers without new calls; original evidence preserved. Interrupted parent may span code revisions."
        )
        run.stopped = "parent interrupted; unattempted cases remain visible"
        if args.out.exists() and any(args.out.iterdir()):
            raise SystemExit("Recovery output must be empty")
        args.out.mkdir(parents=True, exist_ok=True)
        save(run, args.out / "run.json")
        write_report([run], args.out / "report")
        print(args.out.resolve() / "report" / "index.html")
    elif args.command == "regrade":
        from .grading import regrade
        from .report import write_report

        run = Run.model_validate_json(args.run.read_text())
        candidates = {c.id: c for c in [*catalog(), *world_catalog()]}
        for t in run.trials:
            if case := candidates.get(t.scenario):
                try:
                    regrade(t, case)
                except ValueError as error:
                    raise SystemExit(f"{error}; cannot regrade comparably") from error
        run.id += "-regraded"
        run.provenance.update(
            regraded_from=str(args.run.resolve()),
            regrade_reason="Today's catalogue and grader, on the saved end states",
            current_grader_digest=fingerprint()["code_digest"],
        )
        args.out.mkdir(parents=True, exist_ok=True)
        if (args.out / "run.json").exists():
            raise SystemExit("Refusing to overwrite regraded evidence")
        save(run, args.out / "run.json")
        write_report([run], args.out / "report")
        print(args.out.resolve() / "report" / "index.html")


if __name__ == "__main__":
    main()

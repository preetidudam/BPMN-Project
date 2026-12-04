"""
Benchmark runner.

Usage (from the backend directory):
    python -m benchmark.run_benchmark --mode gold
    python -m benchmark.run_benchmark --mode demo
    python -m benchmark.run_benchmark --mode recorded --recorded-dir path/to/outputs
    python -m benchmark.run_benchmark --mode engine

Modes (all offline; none calls an external API):
    engine    Runs the independent extraction engine (engine.extract_process) and adds the engine
              evaluation (benchmark/engine_eval.py), reported per verification status and scope.
    gold      Scores every gold model against itself. Must score 100%; validates the scorer.
    demo      Scores the existing no-API-key fallback (deepseek_extractor.get_demo_fallback_response).
    recorded  Re-scores previously captured outputs: <recorded-dir>/<case_id>.json containing a
              BPMNModelResponse JSON object (or {"model": {...}}). Missing files count as no output.

Each run writes to <out>/<run_id>/:
    run.json         run metadata: mode, git commit and dirty flag, Python/NetworkX versions, case file hashes
    cases/<id>.json  prediction and full score for each case
    summary.json     aggregate metrics
    summary.md       human-readable summary
    rubric_sheet.csv sheet for the human A-J rubric grading (V1 spec Part 5)
"""

import argparse
import csv
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import networkx

from benchmark.compare import score_case
from benchmark.engine_eval import engine_markdown, evaluate_case, summarize_engine
from benchmark.gold_schema import GoldCase, case_files, file_sha256, load_cases


DEFAULT_SPLITS = ["frozen", "sample", "dev"]
RUBRIC_COLUMNS = [
    "A_structural", "B_semantic", "C_completeness", "D_path", "E_actor_lane",
    "F_gateway", "G_condition", "H_loop", "I_parallelism", "J_xml",
]


def _git_info() -> Dict[str, Any]:
    def run(*args: str) -> Optional[str]:
        try:
            return subprocess.run(["git", *args], cwd=BACKEND_DIR, capture_output=True, text=True,
                                  check=True).stdout.strip()
        except Exception:
            return None
    status = run("status", "--porcelain")
    return {"commit": run("rev-parse", "HEAD"), "dirty": bool(status) if status is not None else None}


def _predictor(mode: str, recorded_dir: Optional[Path]) -> Callable[[GoldCase], Optional[Any]]:
    if mode == "gold":
        return lambda case: case.model
    if mode == "demo":
        from deepseek_extractor import get_demo_fallback_response
        return lambda case: get_demo_fallback_response(case.text)
    if mode == "recorded":
        if recorded_dir is None:
            raise SystemExit("--recorded-dir is required for --mode recorded")

        def load(case: GoldCase) -> Optional[Any]:
            path = recorded_dir / f"{case.id}.json"
            if not path.exists():
                return None
            data = json.loads(path.read_text(encoding="utf-8"))
            return data.get("model", data) if isinstance(data, dict) else data
        return load
    if mode == "engine":
        from engine import extract_process
        return lambda case: extract_process(case.text)
    raise SystemExit(f"Unknown mode '{mode}'")


def _mean(values: List[float]) -> Optional[float]:
    return round(sum(values) / len(values), 4) if values else None


def summarize(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    scored = [r for r in results if r["status"] == "scored"]
    fatal_counts: Dict[str, int] = {}
    major_counts: Dict[str, int] = {}
    for r in scored:
        for err in r["critical_errors"]["fatal"]:
            key = err.split("(")[0]
            fatal_counts[key] = fatal_counts.get(key, 0) + 1
        for err in r["critical_errors"]["major"]:
            key = err.split("(")[0]
            major_counts[key] = major_counts.get(key, 0) + 1
    return {
        "cases_total": len(results),
        "cases_scored": len(scored),
        "cases_clarification_expected": sum(r["status"] == "clarification_expected" for r in results),
        "cases_without_valid_output": sum(r["status"] in ("no_output", "schema_invalid") for r in results),
        "exact_behaviour_matches": sum(bool(r["exact_behaviour_match"]) for r in scored),
        "mean_task_f1": _mean([r["tasks"]["f1"] for r in scored]),
        "mean_actor_accuracy": _mean([r["actors"]["accuracy"] for r in scored]),
        "mean_profile_agreement": _mean([r["behaviour"]["profile_agreement"] for r in scored]),
        "mean_trace_recall": _mean([r["behaviour"]["trace_recall"] for r in scored]),
        "mean_trace_precision": _mean([r["behaviour"]["trace_precision"] for r in scored]),
        "mean_condition_label_accuracy": _mean([r["conditions"]["label_accuracy"] for r in scored
                                                if r["conditions"]["label_accuracy"] is not None]),
        "semantic_validator_valid": sum(r["semantic_validator"]["status"] == "valid" for r in scored),
        "structural_validator_valid": sum(bool(r["structural_validator"]["valid"]) for r in scored),
        "cases_with_fatal_errors": sum(bool(r["critical_errors"]["fatal"]) for r in scored),
        "cases_with_major_errors": sum(bool(r["critical_errors"]["major"]) for r in scored),
        "fatal_error_counts": dict(sorted(fatal_counts.items())),
        "major_error_counts": dict(sorted(major_counts.items())),
    }


def _summary_markdown(meta: Dict[str, Any], summary: Dict[str, Any], results: List[Dict[str, Any]]) -> str:
    lines = [
        f"# Benchmark run `{meta['run_id']}`",
        "",
        f"- Mode: `{meta['mode']}`",
        f"- Splits: {', '.join(meta['splits'])}",
        f"- Git commit: `{meta['git']['commit']}` (dirty working tree: {meta['git']['dirty']})",
        f"- Cases: {summary['cases_total']} ({summary['cases_scored']} scored, "
        f"{summary['cases_clarification_expected']} clarification cases)",
        "",
        "| Metric | Value |",
        "|---|---|",
    ]
    for key in ("exact_behaviour_matches", "mean_task_f1", "mean_actor_accuracy", "mean_profile_agreement",
                "mean_trace_recall", "mean_trace_precision", "mean_condition_label_accuracy",
                "structural_validator_valid", "semantic_validator_valid", "cases_with_fatal_errors",
                "cases_with_major_errors"):
        lines.append(f"| {key} | {summary[key]} |")
    lines += ["", "| Case | Status | Task F1 | Actors | Profile | Traces R/P | Labels | Semantic | Critical errors |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        if r["status"] != "scored":
            lines.append(f"| {r['case_id']} | {r['status']} | | | | | | | |")
            continue
        crit = r["critical_errors"]["fatal"] + r["critical_errors"]["major"]
        lines.append(
            f"| {r['case_id']} | {'exact' if r['exact_behaviour_match'] else 'scored'} | {r['tasks']['f1']} | "
            f"{r['actors']['accuracy']} | {r['behaviour']['profile_agreement']} | "
            f"{r['behaviour']['trace_recall']}/{r['behaviour']['trace_precision']} | "
            f"{r['conditions']['label_accuracy']} | {r['semantic_validator']['status']} | {', '.join(crit) or '-'} |"
        )
    lines += ["", "Behavioural metrics are automatic evidence. The A-J rubric grades in `rubric_sheet.csv` "
              "are completed by a human reviewer."]
    return "\n".join(lines) + "\n"


def run(mode: str, splits: List[str], out_dir: Path, run_id: Optional[str] = None,
        recorded_dir: Optional[Path] = None) -> Dict[str, Any]:
    cases = load_cases(splits)
    predict = _predictor(mode, recorded_dir)
    run_id = run_id or f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{mode}"
    target = out_dir / run_id
    (target / "cases").mkdir(parents=True, exist_ok=True)

    results: List[Dict[str, Any]] = []
    engine_records: List[Dict[str, Any]] = []
    for case in cases:
        engine_payload = None
        if mode == "engine":
            engine_result = predict(case)
            engine_records.append(evaluate_case(case, engine_result))
            engine_payload = engine_result.model_dump(mode="json", exclude={"text"})
            predicted = engine_result.model
        else:
            predicted = predict(case)
        score = score_case(case, predicted)
        results.append(score)
        if predicted is not None and hasattr(predicted, "model_dump"):
            predicted = predicted.model_dump(by_alias=True)
        payload = {"case_id": case.id, "prediction": predicted, "score": score}
        if engine_payload is not None:
            payload["engine"] = {"result": engine_payload, "evaluation": engine_records[-1]}
        (target / "cases" / f"{case.id}.json").write_text(json.dumps(payload, indent=2, sort_keys=True),
                                                          encoding="utf-8")

    meta = {
        "run_id": run_id,
        "mode": mode,
        "splits": splits,
        "recorded_dir": str(recorded_dir) if recorded_dir else None,
        "git": _git_info(),
        "python": platform.python_version(),
        "networkx": networkx.__version__,
        "case_files": {p.name: file_sha256(p) for p in case_files(splits)},
    }
    summary = summarize(results)
    markdown = _summary_markdown(meta, summary, results)
    if mode == "engine":
        summary["engine"] = summarize_engine(engine_records)
        markdown += "\n" + engine_markdown(summary["engine"])
    (target / "run.json").write_text(json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8")
    (target / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    (target / "summary.md").write_text(markdown, encoding="utf-8")

    with (target / "rubric_sheet.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["case_id", "status", "auto_task_f1", "auto_profile_agreement", "auto_critical_errors",
                         *RUBRIC_COLUMNS, "reviewer", "notes"])
        for r in results:
            crit = "; ".join(r.get("critical_errors", {}).get("fatal", []) + r.get("critical_errors", {}).get("major", [])) \
                if r["status"] == "scored" else r["status"]
            writer.writerow([r["case_id"], r["status"], r.get("tasks", {}).get("f1", ""),
                             r.get("behaviour", {}).get("profile_agreement", ""), crit,
                             *[""] * len(RUBRIC_COLUMNS), "", ""])

    return {"run_dir": str(target), "summary": summary, "results": results}


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline BPMN extraction benchmark")
    parser.add_argument("--mode", choices=["gold", "demo", "recorded", "engine"], required=True)
    parser.add_argument("--splits", default=",".join(DEFAULT_SPLITS),
                        help="Comma-separated splits: frozen, sample, dev, heldout")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent / "results"))
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--recorded-dir", default=None)
    args = parser.parse_args()

    outcome = run(
        mode=args.mode,
        splits=[s.strip() for s in args.splits.split(",") if s.strip()],
        out_dir=Path(args.out),
        run_id=args.run_id,
        recorded_dir=Path(args.recorded_dir) if args.recorded_dir else None,
    )
    print(json.dumps(outcome["summary"], indent=2))
    print(f"Results written to {outcome['run_dir']}")


if __name__ == "__main__":
    main()

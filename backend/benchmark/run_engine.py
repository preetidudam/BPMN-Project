"""Runs the rule engine on every benchmark case and writes the evaluation report.

    python -m benchmark.run_engine [--splits frozen,sample,dev] [--out benchmark/results/engine]
"""
import argparse
import json
from pathlib import Path

from benchmark.engine_eval import engine_markdown, evaluate_case, summarize_engine
from benchmark.gold_schema import load_cases
from engine.extractor import extract_process


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", default="frozen,sample,dev")
    ap.add_argument("--out", default="benchmark/results/engine")
    args = ap.parse_args()

    records = []
    for case in load_cases(args.splits.split(",")):
        result = extract_process(case.text)
        rec = evaluate_case(case, result)
        rec["engine_status"] = result.status
        records.append(rec)

    summary = summarize_engine(records)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "records.json").write_text(json.dumps(records, indent=2, default=str), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    (out / "summary.md").write_text(engine_markdown(summary), encoding="utf-8")
    print(engine_markdown(summary))
    bad = [(r["case_id"], r["expected_status"], r["status"]) for r in records if r["expected_status"] != r["status"]]
    print(f"\nStatus mismatches ({len(bad)}):")
    for b in bad:
        print("  ", *b)


if __name__ == "__main__":
    main()

"""
Tests for the engine benchmark machinery (P1 Step 5): dataset expansion, scopes,
verification grouping, metric calculations and the 'engine' runner mode.

These tests check that the evaluation is computed correctly. They deliberately do NOT
assert engine performance; measured results are reported by
    python -m benchmark.run_benchmark --mode engine

Run from the backend directory with the project venv:
    %LOCALAPPDATA%\\venvs\\bpmn-project-p1\\Scripts\\python.exe test_engine_benchmark.py
"""

import sys
import tempfile
from pathlib import Path

from benchmark.engine_eval import evaluate_case, summarize_engine, engine_markdown
from benchmark.gold_schema import CASES_DIR, load_cases
from benchmark.run_benchmark import run
from engine.ir import Ambiguity, EngineResult, UnsupportedConstruct, Span
from models import BPMNModelResponse


ALL_SPLITS = ["frozen", "sample", "dev"]


def _cases():
    return {c.id: c for c in load_cases(ALL_SPLITS)}


def _result(status, model=None, ambiguities=(), unsupported=()):
    return EngineResult(status=status, text="", model=model, ambiguities=list(ambiguities),
                        unsupported=list(unsupported))


def test_dataset_expansion():
    cases = _cases()
    expected = [f"DEV-{n}" for n in range(13, 33)] + [f"DEV-P{n:02d}" for n in range(1, 13)] \
        + [f"DEV-C{n:02d}" for n in range(1, 19)]
    missing = [cid for cid in expected if cid not in cases]
    assert not missing, f"missing cases: {missing}"
    for cid in expected:
        assert cases[cid].split == "dev" and cases[cid].verification.status == "draft", cid
    for cid in [f"DEV-P{n:02d}" for n in range(1, 13)]:
        case = cases[cid]
        original = cases[case.paraphrase_of]
        assert case.model == original.model, f"{cid} must share the gold model of {original.id}"
    for cid in [f"TC-V1-{n:02d}" for n in range(1, 11)]:
        assert cases[cid].verification.status == "spec"
    assert load_cases(["heldout"]) == [], "held-out cases are written by the team, not during development"
    assert not list((CASES_DIR / "dev").glob("HELDOUT*"))
    print(f"Dataset: {len(expected)} new draft cases present; paraphrases share gold models; frozen cases unchanged; "
          "held-out empty and separate")


def test_scopes_are_derived_from_gold_data():
    cases = _cases()
    expectations = {
        "TC-V1-01": ("p1", "ok"), "TC-V1-02": ("unsupported", "unsupported_construct"),
        "TC-V1-08": ("unsupported", "unsupported_construct"), "DEV-24": ("p1", "ok"),
        "DEV-C01": ("unsupported", "unsupported_construct"), "DEV-C13": ("p1", "ok"),
        "DEV-25": ("clarification", "needs_clarification"), "DEV-30": ("clarification", "no_process_found"),
        "DEV-32": ("unsupported", "out_of_scope"), "DEV-P01": ("p1", "ok"),
    }
    for cid, (scope, status) in expectations.items():
        assert (cases[cid].scope(), cases[cid].expected_engine_status()) == (scope, status), cid
    assert cases["DEV-C01"].expected_constructs() == {"CONDITIONAL"}
    print("Scopes and expected statuses derived from categories, expects_model and expected_status")


def test_metric_calculations():
    cases = _cases()
    p1 = cases["TC-V1-01"]
    good = evaluate_case(p1, _result("ok", p1.model))
    assert good["score"]["exact_match"] and good["score"]["task_f1"] == 1.0
    declined = evaluate_case(p1, _result("needs_clarification"))
    assert not declined["produced_model"] and "score" not in declined

    xor = cases["TC-V1-02"]
    flattened_model = BPMNModelResponse.model_validate({
        "tasks": [{"id": t.id, "name": t.name, "actor": t.actor} for t in xor.model.tasks],
        "events": [{"id": "s", "type": "start", "name": "S"}, {"id": "e", "type": "end", "name": "E"}],
        "gateways": [],
        "sequence_flows": [{"from": a, "to": b} for a, b in
                           zip(["s"] + [t.id for t in xor.model.tasks], [t.id for t in xor.model.tasks] + ["e"])],
    })
    flat = evaluate_case(xor, _result("ok", flattened_model))
    assert flat["flattened"] and any("MUTUAL_EXCLUSION_INVERSION" in e for e in flat["score"]["fatal_errors"])
    detected = evaluate_case(xor, _result("unsupported_construct", unsupported=[UnsupportedConstruct(
        kind="CONDITIONAL", marker=Span(start=0, end=2, text="If"), message="m")]))
    assert detected["declined_as_unsupported"] and detected["all_expected_kinds_detected"] and not detected["flattened"]

    clar = cases["DEV-25"]
    hit = evaluate_case(clar, _result("needs_clarification", ambiguities=[Ambiguity(type="UNKNOWN_ACTOR", message="m")]))
    assert hit["type_hits"] == ["UNKNOWN_ACTOR"] and not hit["invented_model"]
    no_proc = evaluate_case(cases["DEV-30"], _result("no_process_found"))
    assert no_proc["type_hits"] == ["NO_PROCESS_FOUND"], "status-derived ambiguity types count"

    summary = summarize_engine([good, declined, flat, detected, hit, no_proc])
    spec = summary["by_verification"]["spec"]
    assert spec["p1_scope"]["cases"] == 2 and spec["p1_scope"]["false_positive_declines"] == 1
    assert spec["p1_scope"]["false_positive_decline_rate"] == 0.5 and spec["p1_scope"]["exact_match_rate"] == 0.5
    assert spec["out_of_scope"]["flattened_models"] == ["TC-V1-02"]
    assert summary["by_verification"]["draft"]["clarification"]["type_recall"] == 1.0
    assert summary["acceptance_eligible_cases"] == 0 and summary["by_verification"]["verified"] == {"cases": 0}
    assert "Acceptance-eligible (verified) cases: **0**" in engine_markdown(summary)
    print("Metrics: exact match, false declines, flattening with fatal errors, detection, clarification types, "
          "verification grouping")


def test_heldout_and_verified_grouping():
    cases = _cases()
    heldout = cases["DEV-13"].model_copy(update={"split": "heldout", "id": "HELDOUT-TEST"})
    verified = cases["DEV-14"].model_copy(update={"verification": cases["DEV-14"].verification.model_copy(
        update={"status": "verified"})})
    records = [evaluate_case(heldout, _result("ok", heldout.model)), evaluate_case(verified, _result("ok", verified.model))]
    summary = summarize_engine(records)
    assert summary["by_verification"]["heldout"]["cases"] == 1 and summary["by_verification"]["draft"]["cases"] == 0
    assert summary["acceptance_eligible_cases"] == 1
    print("Grouping: held-out and verified cases are reported in their own groups")


def test_paraphrase_consistency():
    cases = _cases()
    original = evaluate_case(cases["TC-V1-01"], _result("ok", cases["TC-V1-01"].model))
    same = evaluate_case(cases["DEV-P01"], _result("ok", cases["DEV-P01"].model))
    different = evaluate_case(cases["DEV-P02"], _result("needs_clarification"))
    para = summarize_engine([original, same, different])["paraphrases"]
    group = para["groups"]["TC-V1-01"]
    assert group["consistent_with_original"] == ["DEV-P01"] and group["inconsistent"] == {"DEV-P02": "needs_clarification"}
    assert para["consistency_rate"] == 0.5
    print("Paraphrase consistency computed against the original wording across verification statuses")


def test_engine_runner_mode():
    with tempfile.TemporaryDirectory() as tmp:
        outcome = run("engine", ["frozen"], Path(tmp), run_id="engine")
        engine = outcome["summary"]["engine"]
        assert engine["by_verification"]["spec"]["cases"] == 10
        assert engine["by_verification"]["draft"]["cases"] == 0
        markdown = (Path(tmp) / "engine" / "summary.md").read_text(encoding="utf-8")
        assert "## Independent engine evaluation" in markdown
        case_file = (Path(tmp) / "engine" / "cases" / "TC-V1-01.json").read_text(encoding="utf-8")
        assert '"evaluation"' in case_file and '"result"' in case_file
    print("Runner: engine mode writes per-case engine results and the stratified evaluation")


def run_all():
    tests = [
        test_dataset_expansion,
        test_scopes_are_derived_from_gold_data,
        test_metric_calculations,
        test_heldout_and_verified_grouping,
        test_paraphrase_consistency,
        test_engine_runner_mode,
    ]
    failures = []
    for test in tests:
        try:
            test()
        except AssertionError as exc:
            failures.append(f"{test.__name__}: {exc}")
            print(f"FAILED {test.__name__}: {exc}")
    print("\n" + "=" * 70)
    if failures:
        print(f"{len(failures)} of {len(tests)} ENGINE BENCHMARK TESTS FAILED")
        sys.exit(1)
    print(f"ALL {len(tests)} ENGINE BENCHMARK TESTS PASSED")


if __name__ == "__main__":
    run_all()

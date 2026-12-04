"""
Self-tests for the offline benchmark (backend/benchmark/).

Covers:
- Gold case files load, IDs are unique, held-out cases are kept separate from development cases.
- Frozen and sample input texts are identical to their sources (spec and frontend samples).
- Every gold model passes the structural and semantic validators and generates valid XML.
- Every gold model scores as an exact behavioural match against itself.
- Deliberately broken variants of frozen cases are caught as the expected critical errors.
- Equivalent variants (renamed IDs, paraphrased names, no merge gateway) are not penalised.
- The runner works in gold, recorded and demo modes and writes its outputs.

Run from the backend directory:  python test_benchmark_harness.py
"""

import copy
import json
import re
import sys
import tempfile
from pathlib import Path

from benchmark.compare import score_case
from benchmark.gold_schema import CASES_DIR, load_cases
from benchmark.run_benchmark import run
from bpmn_generator import generate_bpmn_xml
from process_validator import validate_process, validate_bpmn_xml
from semantic_validator import validate_semantics


REPO_ROOT = Path(__file__).resolve().parent.parent
ALL_SPLITS = ["frozen", "sample", "dev"]


def _cases():
    return {c.id: c for c in load_cases(ALL_SPLITS)}


def _gold_dict(case):
    return case.model.model_dump(by_alias=True)


def _fatal(score):
    return [e.split("(")[0] for e in score["critical_errors"]["fatal"]]


def _major(score):
    return [e.split("(")[0] for e in score["critical_errors"]["major"]]


# -------------------------------------------------------------
# Dataset integrity
# -------------------------------------------------------------

def test_dataset_integrity():
    print("=" * 70)
    print("DATASET INTEGRITY")
    print("=" * 70)
    cases = load_cases(ALL_SPLITS)
    by_split = {}
    for c in cases:
        by_split.setdefault(c.split, []).append(c.id)
    print({k: len(v) for k, v in by_split.items()})
    assert len(by_split["frozen"]) == 10
    assert len(by_split["sample"]) == 4
    assert len(by_split["dev"]) >= 12

    heldout = load_cases(["heldout"])
    assert heldout == [] or not ({c.id for c in heldout} & {c.id for c in cases}), "held-out IDs overlap dev IDs"
    assert not any((CASES_DIR / "dev").glob("HELDOUT*")), "held-out cases must not live in the dev folder"

    spec = (REPO_ROOT / "V1_BPMN_BENCHMARK_SPECIFICATION.md").read_text(encoding="utf-8")
    spec_texts = dict(re.findall(r'`(TC-V1-\d\d)`.*?#### 4\. Input Text\n> "(.*?)"\n', spec, re.S))
    for cid, text in spec_texts.items():
        assert _cases()[cid].text == text, f"{cid} text differs from the frozen specification"

    samples = (REPO_ROOT / "frontend" / "src" / "samples.js").read_text(encoding="utf-8")
    sample_texts = re.findall(r"text: '(.*?)',\n", samples, re.S)
    gold_samples = sorted(c.text for c in cases if c.split == "sample")
    assert gold_samples == sorted(sample_texts), "sample case texts differ from frontend/src/samples.js"

    for c in cases:
        if c.split == "frozen":
            assert c.verification.status == "spec", c.id
        else:
            assert c.verification.status == "draft", f"{c.id} must stay draft until the team signs it off"
    print("Frozen texts match the spec; sample texts match samples.js; held-out split is separate")


def test_gold_models_are_valid():
    for c in load_cases(ALL_SPLITS):
        if not c.expects_model:
            continue
        assert validate_process(c.model)["valid"], f"{c.id} fails validate_process"
        assert validate_semantics(c.model)["status"] == "valid", f"{c.id} fails validate_semantics"
        assert validate_bpmn_xml(generate_bpmn_xml(c.model))["valid"], f"{c.id} XML fails validation"
    print("All gold models pass the structural validator, the semantic validator and XML generation")


# -------------------------------------------------------------
# Scorer self-test
# -------------------------------------------------------------

def test_gold_self_score_is_exact():
    print("\n" + "=" * 70)
    print("GOLD SELF-SCORE")
    print("=" * 70)
    for c in load_cases(ALL_SPLITS):
        score = score_case(c, c.model)
        if not c.expects_model:
            assert score["status"] == "clarification_expected"
            continue
        assert score["exact_behaviour_match"], f"{c.id} does not match itself: {json.dumps(score, indent=1)[:800]}"
        assert score["tasks"]["f1"] == 1.0 and score["behaviour"]["profile_agreement"] == 1.0
    print("Every gold model is an exact behavioural match for itself")


def _perturbed(case_id, mutate):
    case = _cases()[case_id]
    model = copy.deepcopy(_gold_dict(case))
    mutate(model)
    return case, model


def _set_flows(model, spec):
    model["sequence_flows"] = []
    for part in [p.strip() for p in spec.split(";") if p.strip()]:
        edge, _, label = part.partition(":")
        src, tgt = [x.strip() for x in edge.split(">")]
        model["sequence_flows"].append({"from": src, "to": tgt, "label": label.strip() or None})


def test_perturbations_are_detected():
    print("\n" + "=" * 70)
    print("DELIBERATELY BROKEN VARIANTS")
    print("=" * 70)

    def remove_loop(m):
        for f in m["sequence_flows"]:
            if f["from"] == "T3" and f["to"] == "T2":
                f["to"] = "E_END"

    def serialize_parallel(m):
        m["gateways"] = []
        _set_flows(m, "E_START>T1; T1>T2; T2>T3; T3>E_END")

    def linearize_exclusive(m):  # Phase 1 incorrect model #1 applied to TC-V1-02
        m["gateways"] = []
        m["events"] = [e for e in m["events"] if e["id"] in ("E_START", "E_END_APP")]
        _set_flows(m, "E_START>T1; T1>T2; T2>T3; T3>T4; T4>E_END_APP")

    def xor_to_and(m):
        m["gateways"][0]["type"] = "parallel"
        for f in m["sequence_flows"]:
            f["label"] = None

    def and_join_to_xor(m):
        for g in m["gateways"]:
            if g["id"] == "GW_AND_JOIN":
                g["type"] = "exclusive"

    def erase_actors(m):
        for t in m["tasks"]:
            t["actor"] = "Staff"

    def add_unstated_loop(m):
        for f in m["sequence_flows"]:
            if f["from"] == "T3":
                f["to"] = "T1"
        m["events"] = [e for e in m["events"] if e["id"] != "E_END_MOD"]

    def drop_tasks(m):
        m["tasks"] = [t for t in m["tasks"] if t["id"] not in ("T4", "T5", "T8")]
        m["gateways"] = [g for g in m["gateways"] if g["id"] not in ("GW_AND_SPLIT", "GW_AND_JOIN")]
        _set_flows(m, "E_START>T1; T1>T2; T2>GW_XOR_1; GW_XOR_1>T3:Rejected; T3>E_END_REJ; "
                      "GW_XOR_1>T6:Approved; T6>T7; T7>GW_XOR_2; GW_XOR_2>T7:Defective; GW_XOR_2>T9:Passed; T9>E_END_SUCC")

    def strip_labels(m):
        for f in m["sequence_flows"]:
            f["label"] = None

    checks = [
        ("TC-V1-04", "loop removed", remove_loop, "fatal", "LOOP_ERASURE"),
        ("TC-V1-03", "parallel block serialized", serialize_parallel, "fatal", "CONCURRENCY_SERIALIZATION"),
        ("TC-V1-02", "exclusive outcomes linearized (incorrect model #1)", linearize_exclusive, "fatal",
         "MUTUAL_EXCLUSION_INVERSION"),
        ("TC-V1-02", "exclusive gateway made parallel", xor_to_and, "fatal", "MUTUAL_EXCLUSION_INVERSION"),
        ("TC-V1-08", "parallel join replaced by exclusive merge", and_join_to_xor, "fatal", "PREMATURE_ACTIVATION"),
        ("TC-V1-05", "all actors collapsed to Staff", erase_actors, "major", "ACTOR_ERASURE"),
        ("TC-V1-10", "unstated loop added", add_unstated_loop, "major", "LOOP_HALLUCINATION"),
        ("TC-V1-09", "three tasks dropped", drop_tasks, "major", "OMITTED_MAJOR_PHASE"),
        ("TC-V1-02", "condition labels removed", strip_labels, "major", "UNCONDITIONAL_GATEWAYS"),
    ]
    for case_id, desc, mutate, level, expected in checks:
        case, model = _perturbed(case_id, mutate)
        score = score_case(case, model)
        found = _fatal(score) if level == "fatal" else _major(score)
        print(f"{case_id} {desc:52} -> {level}: {sorted(set(found))}")
        assert expected in found, f"{case_id} '{desc}': expected {expected}, got {score['critical_errors']}"
        assert not score["exact_behaviour_match"]


def test_equivalent_variants_are_accepted():
    print()
    # Renamed IDs and paraphrased task names
    case = _cases()["TC-V1-01"]
    renamed = {
        "tasks": [
            {"id": "task_1", "name": "Place the order on the web portal", "actor": "Customer"},
            {"id": "task_2", "name": "Verify the order details", "actor": "Sales Representative"},
            {"id": "task_3", "name": "Pack the items", "actor": "Warehouse Employee"},
            {"id": "task_4", "name": "Deliver the package", "actor": "Courier"},
        ],
        "events": [{"id": "event_1", "type": "start", "name": "Start"}, {"id": "event_2", "type": "end", "name": "End"}],
        "gateways": [],
        "sequence_flows": [{"from": "event_1", "to": "task_1"}, {"from": "task_1", "to": "task_2"},
                           {"from": "task_2", "to": "task_3"}, {"from": "task_3", "to": "task_4"},
                           {"from": "task_4", "to": "event_2"}],
    }
    assert score_case(case, renamed)["exact_behaviour_match"], "renamed/paraphrased variant rejected"

    # TC-V1-07 without the optional exclusive merge gateway (spec allows both)
    case, no_merge = _perturbed("TC-V1-07", lambda m: (
        m.update(gateways=[g for g in m["gateways"] if g["id"] != "GW_XOR_MERGE"]),
        _set_flows(m, "E_START>T1; T1>T2; T2>GW_XOR_SPLIT; GW_XOR_SPLIT>T3:Standard; GW_XOR_SPLIT>T4:Complex; "
                      "T3>T5; T4>T5; T5>E_END")))
    assert score_case(case, no_merge)["exact_behaviour_match"], "variant without merge gateway rejected"

    # TC-V1-02 with a single end event after an exclusive merge (spec allows both)
    case, single_end = _perturbed("TC-V1-02", lambda m: (
        m.update(gateways=m["gateways"] + [{"id": "GW_M", "type": "exclusive", "condition": "Merge"}],
                 events=[e for e in m["events"] if e["id"] != "E_END_REJ"]),
        _set_flows(m, "E_START>T1; T1>T2; T2>GW_XOR; GW_XOR>T3:Yes; GW_XOR>T4:No; T3>GW_M; T4>GW_M; GW_M>E_END_APP")))
    assert score_case(case, single_end)["exact_behaviour_match"], "single-end-event variant rejected"
    print("Equivalent variants (renamed IDs, paraphrased names, optional merge gateway, single end event) accepted")


# -------------------------------------------------------------
# Runner
# -------------------------------------------------------------

def test_runner_modes():
    print()
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "results"

        all_cases = load_cases(ALL_SPLITS)
        n_total = len(all_cases)
        n_models = sum(1 for c in all_cases if c.expects_model)

        gold = run("gold", ALL_SPLITS, out, run_id="gold")
        s = gold["summary"]
        assert s["exact_behaviour_matches"] == s["cases_scored"] == n_models, s
        for name in ("run.json", "summary.json", "summary.md", "rubric_sheet.csv"):
            assert (out / "gold" / name).exists(), name
        assert len(list((out / "gold" / "cases").glob("*.json"))) == n_total
        meta = json.loads((out / "gold" / "run.json").read_text(encoding="utf-8"))
        assert len(meta["case_files"]) == n_total and meta["git"]["commit"]

        recorded = Path(tmp) / "recorded"
        recorded.mkdir()
        for c in load_cases(["frozen"]):
            if c.id != "TC-V1-05":
                (recorded / f"{c.id}.json").write_text(json.dumps({"model": _gold_dict(c)}), encoding="utf-8")
        rec = run("recorded", ["frozen"], out, run_id="recorded", recorded_dir=recorded)
        assert rec["summary"]["exact_behaviour_matches"] == 9
        assert rec["summary"]["cases_without_valid_output"] == 1  # TC-V1-05 deliberately missing

        demo = run("demo", ALL_SPLITS, out, run_id="demo")
        assert demo["summary"]["cases_total"] == n_total
        print(f"Runner: gold {s['exact_behaviour_matches']}/{n_models} exact; recorded 9/10 exact with 1 missing "
              f"output; demo baseline {demo['summary']['exact_behaviour_matches']}/{n_models} exact")


def run_all():
    tests = [
        test_dataset_integrity,
        test_gold_models_are_valid,
        test_gold_self_score_is_exact,
        test_perturbations_are_detected,
        test_equivalent_variants_are_accepted,
        test_runner_modes,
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
        print(f"{len(failures)} of {len(tests)} BENCHMARK HARNESS TESTS FAILED")
        sys.exit(1)
    print(f"ALL {len(tests)} BENCHMARK HARNESS TESTS PASSED")


if __name__ == "__main__":
    run_all()

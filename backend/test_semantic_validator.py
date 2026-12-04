"""
Tests for the semantic validation layer (semantic_validator.py).

Covers:
- The nine incorrect models identified in the Phase 1 analysis.
- No false positives on existing valid models (swimlane fixtures, demo models,
  AI few-shot examples, API test payload, gold benchmark models, XML round-trips).
- Legitimate loop repetition vs unintended repeated execution.
- Nested exclusive/parallel structures, valid and invalid.
- Inconclusive simulations are never reported as valid.
- Issue categories separate BPMN specification violations from V1-subset restrictions.

Run from the backend directory:  python test_semantic_validator.py
"""

import json
import re
import sys

from semantic_validator import validate_semantics
from process_validator import validate_process, validate_bpmn_xml, parse_bpmn_xml_to_dict
from bpmn_generator import generate_bpmn_xml
from deepseek_extractor import get_demo_fallback_response, FEW_SHOT_EXAMPLES


# -------------------------------------------------------------
# Model-building helpers
# -------------------------------------------------------------

def S(id="s"):
    return {"id": id, "type": "start", "name": "Start"}


def E(id="e"):
    return {"id": id, "type": "end", "name": "End"}


def T(id, actor="Staff"):
    return {"id": id, "name": f"Task {id}", "actor": actor}


def X(id):
    return {"id": id, "type": "exclusive", "condition": f"Decision {id}?"}


def P(id):
    return {"id": id, "type": "parallel", "condition": f"Parallel {id}"}


def F(src, tgt, label=None):
    return {"from": src, "to": tgt, "label": label}


def model(tasks, events, gateways, flows):
    return {"tasks": tasks, "events": events, "gateways": gateways, "sequence_flows": flows}


def codes(report, severity="error"):
    return {i["code"] for i in report["issues"] if i["severity"] == severity}


def category_of(report, code):
    return {i["category"] for i in report["issues"] if i["code"] == code}


# -------------------------------------------------------------
# The nine incorrect models from the Phase 1 analysis
# -------------------------------------------------------------

INCORRECT_MODELS = {
    "1_linearised_exclusive_outcomes": model(
        [T("a"), T("b"), T("c")], [S(), E()], [],
        [F("s", "a"), F("a", "b"), F("b", "c"), F("c", "e")]),
    "2_and_split_joined_by_xor": model(
        [T("a"), T("b"), T("c")], [S(), E()], [P("g1"), X("g2")],
        [F("s", "g1"), F("g1", "a"), F("g1", "b"), F("a", "g2"), F("b", "g2"), F("g2", "c"), F("c", "e")]),
    "3_and_split_without_join": model(
        [T("a"), T("b"), T("c")], [S(), E()], [P("g1")],
        [F("s", "g1"), F("g1", "a"), F("g1", "b"), F("a", "c"), F("b", "c"), F("c", "e")]),
    "4_disconnected_cycle_island": model(
        [T("a"), T("x"), T("y")], [S(), E()], [],
        [F("s", "a"), F("a", "e"), F("x", "y"), F("y", "x")]),
    "5_xor_branch_trapped_in_loop": model(
        [T("a"), T("b"), T("c")], [S(), E()], [X("g")],
        [F("s", "a"), F("a", "g"), F("g", "b", "ok"), F("b", "e"), F("g", "c", "no"), F("c", "c")]),
    "6_task_split_without_gateway": model(
        [T("a"), T("b"), T("c")], [S(), E()], [],
        [F("s", "a"), F("a", "b"), F("a", "c"), F("b", "e"), F("c", "e")]),
    "7_duplicate_task_ids": model(
        [T("a"), T("a")], [S(), E()], [],
        [F("s", "a"), F("a", "e")]),
    "8_xor_with_unlabeled_branches": model(
        [T("a"), T("b"), T("c")], [S(), E()], [X("g")],
        [F("s", "a"), F("a", "g"), F("g", "b"), F("g", "c"), F("b", "e"), F("c", "e")]),
    "9_xor_merge_without_split": model(
        [T("a"), T("b")], [S(), E()], [X("g")],
        [F("s", "a"), F("s", "b"), F("a", "g"), F("b", "g"), F("g", "e")]),
}

# Error codes each model must raise. Model 1 is internally sound (a plain sequence); its defect
# exists only relative to the source text, so it is detected by the benchmark comparison
# (test_benchmark_harness.py), not by a model-only validator.
EXPECTED_CODES = {
    "1_linearised_exclusive_outcomes": set(),
    "2_and_split_joined_by_xor": {"SPLIT_JOIN_MISMATCH", "LACK_OF_SYNCHRONIZATION"},
    "3_and_split_without_join": {"PARALLEL_WITHOUT_JOIN", "LACK_OF_SYNCHRONIZATION"},
    "4_disconnected_cycle_island": {"UNREACHABLE_ELEMENT", "LOOP_WITHOUT_EXIT"},
    "5_xor_branch_trapped_in_loop": {"LOOP_WITHOUT_EXIT", "LIVELOCK"},
    "6_task_split_without_gateway": {"IMPLICIT_SPLIT"},
    "7_duplicate_task_ids": {"DUPLICATE_ID"},
    "8_xor_with_unlabeled_branches": {"XOR_UNLABELED_SPLIT"},
    "9_xor_merge_without_split": {"IMPLICIT_SPLIT", "LACK_OF_SYNCHRONIZATION"},
}


def test_nine_incorrect_models():
    print("=" * 70)
    print("NINE INCORRECT MODELS FROM PHASE 1")
    print("=" * 70)
    for name, m in INCORRECT_MODELS.items():
        report = validate_semantics(m)
        found = codes(report)
        expected = EXPECTED_CODES[name]
        print(f"{name:36} status={report['status']:9} errors={sorted(found)}")
        assert expected <= found, f"{name}: expected {sorted(expected)}, got {sorted(found)}"
        if expected:
            assert report["status"] == "invalid", f"{name} must be invalid"
        else:
            assert report["status"] == "valid", f"{name}: a plain sequence is sound on its own"


def test_existing_structural_validator_unchanged():
    # The structural layer keeps its existing behaviour: it accepts all nine models.
    for name, m in INCORRECT_MODELS.items():
        assert validate_process(m)["valid"] is True, f"validate_process behaviour changed for {name}"


# -------------------------------------------------------------
# No false positives on existing valid models
# -------------------------------------------------------------

# Copied from test_swimlanes.py (defined inside run_all_tests there, so not importable)
SWIMLANE_MODELS = {
    "loan": {
        "tasks": [
            {"id": "task_apply", "name": "Submit Loan Application", "actor": "Customer"},
            {"id": "task_review", "name": "Review Credit History", "actor": "Bank System"},
            {"id": "task_assess", "name": "Assess Risk Profile", "actor": "Credit Team"},
            {"id": "task_notify", "name": "Send Decision Notice", "actor": "Bank System"},
        ],
        "events": [{"id": "start_loan", "type": "start", "name": "Application Initiated"},
                   {"id": "end_loan", "type": "end", "name": "Loan Finalized"}],
        "gateways": [{"id": "gw_eligible", "type": "exclusive", "condition": "Credit Score >= 700?"}],
        "sequence_flows": [
            {"id": "f1", "from": "start_loan", "to": "task_apply", "label": ""},
            {"id": "f2", "from": "task_apply", "to": "task_review", "label": ""},
            {"id": "f3", "from": "task_review", "to": "gw_eligible", "label": ""},
            {"id": "f4", "from": "gw_eligible", "to": "task_assess", "label": "Eligible"},
            {"id": "f5", "from": "gw_eligible", "to": "task_notify", "label": "Ineligible"},
            {"id": "f6", "from": "task_assess", "to": "task_notify", "label": ""},
            {"id": "f7", "from": "task_notify", "to": "end_loan", "label": ""},
        ],
    },
    "onboarding": {
        "tasks": [
            {"id": "task_contract", "name": "Issue Employment Contract", "actor": "HR"},
            {"id": "task_setup_laptop", "name": "Setup Laptop and Workstation", "actor": "IT"},
            {"id": "task_welcome", "name": "Conduct First Day Orientation", "actor": "HR"},
        ],
        "events": [{"id": "start_hire", "type": "start", "name": "New Employee Hired"},
                   {"id": "end_hire", "type": "end", "name": "Onboarding Complete"}],
        "gateways": [],
        "sequence_flows": [
            {"id": "flow_1", "from": "start_hire", "to": "task_contract"},
            {"id": "flow_2", "from": "task_contract", "to": "task_setup_laptop"},
            {"id": "flow_3", "from": "task_setup_laptop", "to": "task_welcome"},
            {"id": "flow_4", "from": "task_welcome", "to": "end_hire"},
        ],
    },
    "restaurant": {
        "tasks": [
            {"id": "task_order", "name": "Take Food Order", "actor": "Staff"},
            {"id": "task_cook", "name": "Cook Meal", "actor": "Staff"},
            {"id": "task_serve", "name": "Deliver Meal to Table", "actor": "Staff"},
        ],
        "events": [{"id": "start_rest", "type": "start", "name": "Guest Seated"},
                   {"id": "end_rest", "type": "end", "name": "Order Fulfilled"}],
        "gateways": [],
        "sequence_flows": [
            {"id": "rf1", "from": "start_rest", "to": "task_order"},
            {"id": "rf2", "from": "task_order", "to": "task_cook"},
            {"id": "rf3", "from": "task_cook", "to": "task_serve"},
            {"id": "rf4", "from": "task_serve", "to": "end_rest"},
        ],
    },
    "procurement": {
        "tasks": [
            {"id": "task_req", "name": "Submit Purchase Request", "actor": "Employee"},
            {"id": "task_mgr", "name": "Review & Approve Request", "actor": "Manager"},
            {"id": "task_fin", "name": "Verify Department Budget", "actor": "Finance"},
            {"id": "task_exec", "name": "Executive Board Authorization", "actor": "Finance Director"},
            {"id": "task_po", "name": "Issue Purchase Order", "actor": "Procurement"},
            {"id": "task_ven", "name": "Deliver Goods & Invoice", "actor": "Vendor"},
        ],
        "events": [{"id": "start_proc", "type": "start", "name": "Material Need Identified"},
                   {"id": "end_proc", "type": "end", "name": "Procurement Completed"}],
        "gateways": [{"id": "gw_amount", "type": "exclusive", "condition": "Amount > $50,000?"}],
        "sequence_flows": [
            {"id": "pf1", "from": "start_proc", "to": "task_req"},
            {"id": "pf2", "from": "task_req", "to": "task_mgr"},
            {"id": "pf3", "from": "task_mgr", "to": "task_fin"},
            {"id": "pf4", "from": "task_fin", "to": "gw_amount"},
            {"id": "pf5", "from": "gw_amount", "to": "task_exec", "label": "Over $50k"},
            {"id": "pf6", "from": "gw_amount", "to": "task_po", "label": "Under $50k"},
            {"id": "pf7", "from": "task_exec", "to": "task_po"},
            {"id": "pf8", "from": "task_po", "to": "task_ven"},
            {"id": "pf9", "from": "task_ven", "to": "end_proc"},
        ],
    },
}

# Payload used by test_api_endpoints.py
API_ORDER_PAYLOAD = {
    "tasks": [
        {"id": "task_1", "name": "Place Order on Web Portal", "actor": "Customer"},
        {"id": "task_2", "name": "Validate Payment", "actor": "System"},
        {"id": "task_3", "name": "Pack Goods", "actor": "Warehouse Staff"},
        {"id": "task_4", "name": "Arrange Carrier Pickup", "actor": "Logistics Team"},
        {"id": "task_5", "name": "Deliver Package", "actor": "Carrier"},
    ],
    "events": [{"id": "event_1", "type": "start", "name": "Order Placed"},
               {"id": "event_2", "type": "end", "name": "Order Completed"}],
    "gateways": [{"id": "gateway_1", "type": "parallel", "condition": "Split into Packing & Logistics"},
                 {"id": "gateway_2", "type": "parallel", "condition": "Synchronize Package Ready for Dispatch"}],
    "sequence_flows": [
        {"from": "event_1", "to": "task_1"}, {"from": "task_1", "to": "task_2"},
        {"from": "task_2", "to": "gateway_1"}, {"from": "gateway_1", "to": "task_3"},
        {"from": "gateway_1", "to": "task_4"}, {"from": "task_3", "to": "gateway_2"},
        {"from": "task_4", "to": "gateway_2"}, {"from": "gateway_2", "to": "task_5"},
        {"from": "task_5", "to": "event_2"},
    ],
}


def _few_shot_models():
    outputs = re.findall(r"Output:\n(\{.*?\n\})", FEW_SHOT_EXAMPLES, re.S)
    assert len(outputs) == 3, "Expected three example outputs in FEW_SHOT_EXAMPLES"
    return {f"few_shot_{i + 1}": json.loads(o) for i, o in enumerate(outputs)}


def _existing_valid_models():
    models = {f"swimlanes_{k}": v for k, v in SWIMLANE_MODELS.items()}
    models["api_order_payload"] = API_ORDER_PAYLOAD
    models["demo_leave"] = get_demo_fallback_response("leave manager")
    models["demo_order"] = get_demo_fallback_response("order warehouse")
    models["demo_generic"] = get_demo_fallback_response("A clerk opens the mail. The clerk files it.")
    models.update(_few_shot_models())
    return models


def test_no_false_positives_on_existing_models():
    print("\n" + "=" * 70)
    print("NO FALSE POSITIVES ON EXISTING VALID MODELS")
    print("=" * 70)
    for name, m in _existing_valid_models().items():
        assert validate_process(m)["valid"], f"{name} is not structurally valid; fixture is wrong"
        report = validate_semantics(m)
        warn = sorted(codes(report, "warning"))
        print(f"{name:26} status={report['status']:9} warnings={warn}")
        assert report["status"] == "valid", f"False positive on {name}: {report['errors']}"


def test_no_false_positives_on_gold_models_and_xml_round_trip():
    from benchmark.gold_schema import load_cases
    print("\n" + "=" * 70)
    print("GOLD MODELS AND XML ROUND-TRIP")
    print("=" * 70)
    checked = 0
    for case in load_cases(["frozen", "sample", "dev"]):
        if not case.expects_model:
            continue
        direct = validate_semantics(case.model)
        assert direct["status"] == "valid", f"{case.id}: {direct['errors']}"
        xml = generate_bpmn_xml(case.model)
        assert validate_bpmn_xml(xml)["valid"], f"{case.id}: generated XML fails the structural validator"
        round_trip = validate_semantics(parse_bpmn_xml_to_dict(xml))
        assert round_trip["status"] == "valid", f"{case.id} after XML round-trip: {round_trip['errors']}"
        checked += 1
    print(f"{checked} gold models valid directly and after generate_bpmn_xml -> parse_bpmn_xml_to_dict")


# -------------------------------------------------------------
# Loops: legitimate repetition vs unintended repeated execution
# -------------------------------------------------------------

def test_loop_repetition_is_not_flagged():
    rework = model(
        [T("draft"), T("review"), T("update"), T("publish")], [S(), E()], [X("g")],
        [F("s", "draft"), F("draft", "review"), F("review", "g"), F("g", "update", "Revise"),
         F("update", "review"), F("g", "publish", "Approved"), F("publish", "e")])
    report = validate_semantics(rework)
    assert report["status"] == "valid", report["errors"]
    assert {"review", "update", "g"} <= set(report["repeatable_nodes"])
    assert "LACK_OF_SYNCHRONIZATION" not in codes(report)

    # Loop entered through an exclusive merge gateway, with a parallel block inside the loop body
    loop_with_parallel = model(
        [T("a"), T("b"), T("c"), T("d")], [S(), E()], [X("m"), P("ps"), P("pj"), X("x")],
        [F("s", "a"), F("a", "m"), F("m", "ps"), F("ps", "b"), F("ps", "c"), F("b", "pj"), F("c", "pj"),
         F("pj", "x"), F("x", "m", "Redo"), F("x", "d", "Done"), F("d", "e")])
    report = validate_semantics(loop_with_parallel)
    assert report["status"] == "valid", report["errors"]
    assert {"b", "c"} <= set(report["repeatable_nodes"])
    print("\nLegitimate loop repetition (simple rework, loop around a parallel block): not flagged")


def test_unintended_repetition_is_flagged():
    # Parallel split inside a loop with no join: every iteration adds tokens
    unbounded = model(
        [T("a"), T("b"), T("c")], [S(), E()], [X("m"), P("ps"), X("x")],
        [F("s", "m"), F("m", "ps"), F("ps", "a"), F("ps", "b"), F("a", "x"), F("b", "x"),
         F("x", "m", "Again"), F("x", "c", "Done"), F("c", "e")])
    report = validate_semantics(unbounded)
    assert "LACK_OF_SYNCHRONIZATION" in codes(report), report["errors"]

    # Loop re-entering a parallel join (instead of an exclusive merge) deadlocks
    reentry_at_and = model(
        [T("a"), T("b")], [S(), E()], [P("pj"), X("x")],
        [F("s", "pj"), F("pj", "a"), F("a", "x"), F("x", "pj", "Again"), F("x", "b", "Done"), F("b", "e")])
    report = validate_semantics(reentry_at_and)
    assert "DEADLOCK" in codes(report) or "DEAD_ELEMENT" in codes(report), report["errors"]
    print("Unintended repetition (parallel split without join inside a loop) and loop re-entry at a parallel join: flagged")


# -------------------------------------------------------------
# Nested gateway structures
# -------------------------------------------------------------

def test_valid_nested_structures():
    cases = {
        "xor_in_xor": model(
            [T("a"), T("b"), T("c"), T("d")], [S(), E()], [X("x1"), X("x2"), X("m2"), X("m1")],
            [F("s", "x1"), F("x1", "x2", "A"), F("x1", "c", "B"), F("x2", "a", "A1"), F("x2", "b", "A2"),
             F("a", "m2"), F("b", "m2"), F("m2", "m1"), F("c", "m1"), F("m1", "d"), F("d", "e")]),
        "and_in_xor": model(
            [T("a"), T("b"), T("c")], [S(), E()], [X("x"), P("ps"), P("pj"), X("m")],
            [F("s", "x"), F("x", "ps", "Severe"), F("x", "c", "Minor"), F("ps", "a"), F("ps", "b"),
             F("a", "pj"), F("b", "pj"), F("pj", "m"), F("c", "m"), F("m", "e")]),
        "xor_in_and": model(
            [T("a"), T("b"), T("c"), T("d")], [S(), E()], [P("ps"), X("x"), X("m"), P("pj")],
            [F("s", "ps"), F("ps", "x"), F("ps", "c"), F("x", "a", "Yes"), F("x", "b", "No"), F("a", "m"),
             F("b", "m"), F("m", "pj"), F("c", "pj"), F("pj", "d"), F("d", "e")]),
        "and_in_and": model(
            [T("a"), T("b"), T("c"), T("d")], [S(), E()], [P("p1"), P("p2"), P("j2"), P("j1")],
            [F("s", "p1"), F("p1", "p2"), F("p1", "c"), F("p2", "a"), F("p2", "b"), F("a", "j2"),
             F("b", "j2"), F("j2", "j1"), F("c", "j1"), F("j1", "d"), F("d", "e")]),
        "xor_in_and_in_xor": model(
            [T("a"), T("b"), T("c"), T("d")], [S(), E("e1"), E("e2")],
            [X("x1"), P("ps"), X("x2"), X("m2"), P("pj")],
            [F("s", "x1"), F("x1", "ps", "Go"), F("x1", "d", "Stop"), F("d", "e2"), F("ps", "x2"), F("ps", "c"),
             F("x2", "a", "Yes"), F("x2", "b", "No"), F("a", "m2"), F("b", "m2"), F("m2", "pj"), F("c", "pj"),
             F("pj", "e1")]),
        # Inner parallel branches closed directly by the outer parallel join: a single 3-way join is sound BPMN
        "shared_parallel_join": model(
            [T("a"), T("b"), T("c"), T("d")], [S(), E()], [P("p1"), P("p2"), P("j")],
            [F("s", "p1"), F("p1", "p2"), F("p1", "c"), F("p2", "a"), F("p2", "b"), F("a", "j"), F("b", "j"),
             F("c", "j"), F("j", "d"), F("d", "e")]),
        # Parallel branches ending at the same end event without a join are BPMN-legal and sound
        "parallel_to_same_end": model(
            [T("a"), T("b")], [S(), E()], [P("ps")],
            [F("s", "ps"), F("ps", "a"), F("ps", "b"), F("a", "e"), F("b", "e")]),
    }
    print()
    for name, m in cases.items():
        report = validate_semantics(m)
        print(f"valid nested   {name:24} status={report['status']} pairs="
              f"{[(p['split'], p['join'], p['status']) for p in report['gateway_pairs']]}")
        assert report["status"] == "valid", f"{name}: {report['errors']}"


def test_invalid_nested_structures():
    cases = {
        # Exclusive branch inside a parallel block skips the exclusive merge and goes straight to the join
        "xor_branch_bypasses_merge_to_and_join": (model(
            [T("a"), T("b"), T("c"), T("d")], [S(), E()], [P("ps"), X("x"), P("pj")],
            [F("s", "ps"), F("ps", "x"), F("ps", "c"), F("x", "a", "Yes"), F("x", "b", "No"), F("a", "pj"),
             F("b", "pj"), F("c", "pj"), F("pj", "d"), F("d", "e")]),
            {"DEADLOCK"}),
        # Inner parallel split closed by the outer exclusive merge
        "inner_and_closed_by_outer_xor": (model(
            [T("a"), T("b"), T("c"), T("d")], [S(), E()], [X("x"), P("ps"), X("m")],
            [F("s", "x"), F("x", "ps", "Yes"), F("x", "c", "No"), F("ps", "a"), F("ps", "b"), F("a", "m"),
             F("b", "m"), F("c", "m"), F("m", "d"), F("d", "e")]),
            {"SPLIT_JOIN_MISMATCH", "LACK_OF_SYNCHRONIZATION"}),
        # Exclusive split closed by a parallel join
        "xor_split_closed_by_and_join": (model(
            [T("a"), T("b"), T("c")], [S(), E()], [X("x"), P("pj")],
            [F("s", "x"), F("x", "a", "Yes"), F("x", "b", "No"), F("a", "pj"), F("b", "pj"), F("pj", "c"),
             F("c", "e")]),
            {"SPLIT_JOIN_MISMATCH", "DEADLOCK"}),
        # Loop that can only be left through a parallel gateway
        "loop_exit_through_parallel": (model(
            [T("a"), T("b")], [S(), E()], [X("m"), P("p")],
            [F("s", "m"), F("m", "a"), F("a", "p"), F("p", "m"), F("p", "b"), F("b", "e")]),
            {"LOOP_EXIT_NOT_EXCLUSIVE", "LACK_OF_SYNCHRONIZATION"}),
    }
    for name, (m, expected) in cases.items():
        report = validate_semantics(m)
        found = codes(report)
        print(f"invalid nested {name:38} errors={sorted(found)}")
        assert report["status"] == "invalid", name
        assert expected <= found, f"{name}: expected {sorted(expected)}, got {sorted(found)}"


# -------------------------------------------------------------
# Inconclusive simulations
# -------------------------------------------------------------

def test_inconclusive_is_never_valid():
    width = 18  # 2^18 interleaving states for 18 parallel branches, far above the default limit
    tasks = [T(f"t{i}") for i in range(width)] + [T("after")]
    flows = [F("s", "ps")] + [F("ps", f"t{i}") for i in range(width)] + [F(f"t{i}", "pj") for i in range(width)]
    flows += [F("pj", "after"), F("after", "e")]
    wide = model(tasks, [S(), E()], [P("ps"), P("pj")], flows)
    report = validate_semantics(wide)
    print(f"\nwide parallel block: status={report['status']} states={report['simulation']['states_explored']}")
    assert report["status"] == "inconclusive"
    assert report["valid"] is False
    assert "SIMULATION_INCONCLUSIVE" in codes(report, "inconclusive")
    assert category_of(report, "SIMULATION_INCONCLUSIVE") == {"analysis"}

    small = INCORRECT_MODELS["1_linearised_exclusive_outcomes"]
    limited = validate_semantics(small, max_states=2)
    assert limited["status"] == "inconclusive" and limited["valid"] is False
    assert validate_semantics(small)["status"] == "valid"

    # An inconclusive run never hides an error already found elsewhere
    broken_and_wide = dict(wide, tasks=wide["tasks"] + [T("t0")])
    assert validate_semantics(broken_and_wide)["status"] == "invalid"
    print("Inconclusive simulations are reported as inconclusive, never valid")


# -------------------------------------------------------------
# Issue categories
# -------------------------------------------------------------

def test_issue_categories():
    r = validate_semantics(INCORRECT_MODELS["6_task_split_without_gateway"])
    assert category_of(r, "IMPLICIT_SPLIT") == {"v1_subset"}, "implicit split is BPMN-legal, a V1 restriction"
    r = validate_semantics(INCORRECT_MODELS["7_duplicate_task_ids"])
    assert category_of(r, "DUPLICATE_ID") == {"bpmn_spec"}
    r = validate_semantics(INCORRECT_MODELS["2_and_split_joined_by_xor"])
    assert category_of(r, "LACK_OF_SYNCHRONIZATION") == {"soundness"}
    r = validate_semantics(INCORRECT_MODELS["8_xor_with_unlabeled_branches"])
    assert category_of(r, "XOR_UNLABELED_SPLIT") == {"v1_subset"}

    start_with_incoming = model([T("a")], [S(), E()], [], [F("s", "a"), F("a", "s"), F("a", "e")])
    r = validate_semantics(start_with_incoming)
    assert category_of(r, "START_HAS_INCOMING") == {"bpmn_spec"}

    end_with_outgoing = model([T("a")], [S(), E()], [], [F("s", "a"), F("a", "e"), F("e", "a")])
    r = validate_semantics(end_with_outgoing)
    assert category_of(r, "END_HAS_OUTGOING") == {"bpmn_spec"}

    inclusive = model([T("a")], [S(), E()], [{"id": "g", "type": "inclusive", "condition": "?"}],
                      [F("s", "g"), F("g", "a"), F("a", "e")])
    r = validate_semantics(inclusive)
    assert category_of(r, "UNSUPPORTED_GATEWAY_TYPE") == {"v1_subset"}
    print("\nIssue categories: bpmn_spec / soundness / v1_subset / analysis assigned as expected")


def run_all():
    tests = [
        test_nine_incorrect_models,
        test_existing_structural_validator_unchanged,
        test_no_false_positives_on_existing_models,
        test_no_false_positives_on_gold_models_and_xml_round_trip,
        test_loop_repetition_is_not_flagged,
        test_unintended_repetition_is_flagged,
        test_valid_nested_structures,
        test_invalid_nested_structures,
        test_inconclusive_is_never_valid,
        test_issue_categories,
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
        print(f"{len(failures)} of {len(tests)} SEMANTIC VALIDATOR TESTS FAILED")
        sys.exit(1)
    print(f"ALL {len(tests)} SEMANTIC VALIDATOR TESTS PASSED")


if __name__ == "__main__":
    run_all()

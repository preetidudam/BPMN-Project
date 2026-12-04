"""
End-to-end tests for the independent extraction engine (P1 Step 4):
engine/discourse.py, engine/builder.py, engine/compiler.py, engine/extractor.py.

Covers sequential extraction against gold models, active/passive and list paraphrases,
explicit and implicit start/end events, before/after ordering and conflicts, detection
of conditional/parallel/loop/timer constructs (never flattened), ambiguous actors and
pronouns, joint actors, negation and modality, unparseable clauses, no-process input,
coordination decisions, evidence coverage, both validators, compiler guards and
determinism.

Run from the backend directory with the project venv:
    %LOCALAPPDATA%\\venvs\\bpmn-project-p1\\Scripts\\python.exe test_engine_extraction.py
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import engine.extractor as extractor
import engine.linguistics as linguistics
from benchmark.compare import score_case
from benchmark.gold_schema import load_cases
from engine import extract_process
from engine.compiler import CompilationError, compile_sequence
from engine.ir import Activity, Actor, EndEvent, Evidence, Sequence, Span, StartEvent
from process_validator import validate_process
from semantic_validator import validate_semantics


BACKEND_DIR = Path(__file__).resolve().parent
P1_SCOPE = {"TC-V1-01", "TC-V1-05", "DEV-01", "DEV-02"}


# -------------------------------------------------------------
# Helpers
# -------------------------------------------------------------

def run(text):
    return extract_process(text)


def steps(result):
    return [(t.name, t.actor) for t in result.model.tasks]


def types(result):
    return [a.type for a in result.ambiguities]


def assert_no_model(result):
    assert result.model is None and result.root is None, f"status {result.status} must not carry a model"
    assert result.status != "ok"


def cases():
    return {c.id: c for c in load_cases(["frozen", "sample", "dev"])}


SUCCESS_TEXTS = {
    "trigger": "When a customer order is confirmed, the kitchen prepares the food. The waiter serves the order.",
    "received": "An invoice is received. The clerk checks the invoice. The manager approves the invoice.",
    "explicit_end": "The clerk checks the form. The courier delivers the package and the process ends.",
    "implicit_end": "The clerk checks the form. The courier delivers the package.",
    "before": "Before the courier ships the parcel, the clerk prints the label.",
    "after_anchor": "The clerk prints the label. After the label is printed, the courier ships the parcel.",
    "gerund": "After receiving the form, the clerk checks it. The manager signs the form.",
    "after_trigger": "After the payment is received, the accountant issues a receipt. The clerk files the receipt.",
    "generic": "Incoming inquiries are evaluated. The inquiry is then processed. Finally, the inquiry is archived.",
    "combine": "A support agent categorizes and triages the ticket. The agent closes the ticket.",
    "handoff": "The applicant fills out the form and hands it over to the clerk. The clerk files the form.",
    "nominal": "The clerk prepares the budget. Approval of the budget is then obtained from the finance director.",
    "list": "Order Handling\n\n1. The customer submits the form.\n2. The clerk checks the form.",
}


# -------------------------------------------------------------
# Sequential extraction
# -------------------------------------------------------------

def test_sequential_cases_match_gold():
    print("=" * 70)
    print("SEQUENTIAL CASES AGAINST GOLD MODELS")
    print("=" * 70)
    all_cases = cases()
    for cid in sorted(P1_SCOPE):
        case = all_cases[cid]
        result = run(case.text)
        assert result.status == "ok", f"{cid}: {result.status} {types(result)}"
        score = score_case(case, result.model)
        print(f"{cid:9} [{case.verification.status}] exact={score['exact_behaviour_match']} "
              f"f1={score['tasks']['f1']} | " + " -> ".join(f"{n} [{a}]" for n, a in steps(result)))
        assert score["exact_behaviour_match"], f"{cid}: {score['tasks']} {score['critical_errors']}"


def test_paraphrases_give_the_same_process():
    groups = {
        "TC-V1-01": [
            "An order is placed on the web portal by a customer. The order details are verified by the sales representative. Then, the items are packed by the warehouse employee. Finally, the package is delivered to the customer by the courier, and the process completes.",
            "1. The customer places an order on the web portal.\n2. The sales representative verifies the order details.\n3. The warehouse employee packs the items.\n4. The courier delivers the package to the customer.",
        ],
        "TC-V1-05": [
            "A commercial loan application is submitted by a customer. The documentation is reviewed for completeness by a loan intake officer. Next, the financial risk profile is assessed by a credit analyst. After risk assessment, the final lending decision is made by the branch manager. Finally, the loan agreement package is issued to the customer by the loan administrator, and the process ends.",
        ],
        "DEV-02": [
            "A patient books an appointment through the online portal. The receptionist confirms the booking. On the day of the visit, the nurse records the patient's vital signs. Afterwards, the doctor examines the patient. The doctor then writes a prescription, and the process ends.",
        ],
    }
    all_cases = cases()
    for cid, texts in groups.items():
        expected = steps(run(all_cases[cid].text))
        for text in texts:
            result = run(text)
            assert result.status == "ok", f"{cid} paraphrase: {result.status} {types(result)}"
            assert steps(result) == expected, f"{cid} paraphrase differs:\n{expected}\n{steps(result)}"
            assert score_case(all_cases[cid], result.model)["exact_behaviour_match"]
    print("Paraphrases (passive voice, numbered lists, active voice): identical processes, exact gold matches")


def test_start_and_end_events():
    r = run(SUCCESS_TEXTS["trigger"])
    assert r.status == "ok" and r.start.name == "Customer Order Confirmed" and r.start.derived is None
    assert r.start.evidence.text.startswith("When a customer order is confirmed")
    assert [n for n, _ in steps(r)] == ["Prepare Food", "Serve Order"], "the trigger is not a task"

    r = run(SUCCESS_TEXTS["received"])
    assert r.start.name == "Invoice Received" and [n for n, _ in steps(r)] == ["Check Invoice", "Approve Invoice"]

    r = run("When the customer submits the form, the clerk checks it.")
    assert r.start.derived is not None, "an action someone performs is an activity, not the trigger"
    assert steps(r) == [("Submit Form", "Customer"), ("Check Form", "Clerk")]

    r = run(SUCCESS_TEXTS["explicit_end"])
    assert r.end.name == "Process Ended" and r.end.evidence.text == "the process ends" and r.end.derived is None
    assert steps(r)[-1] == ("Deliver Package", "Courier"), "the termination clause is not a task"

    r = run(SUCCESS_TEXTS["implicit_end"])
    assert r.end.name == "Process Completed" and r.end.derived and r.end.evidence is None
    assert r.start.name == "Process Started" and r.start.derived
    print("Start/end: explicit trigger, received-event trigger, activity vs trigger, explicit and implicit end")


def test_before_after_ordering():
    assert steps(run(SUCCESS_TEXTS["before"])) == [("Print Label", "Clerk"), ("Ship Parcel", "Courier")]
    r = run(SUCCESS_TEXTS["after_anchor"])
    assert steps(r) == [("Print Label", "Clerk"), ("Ship Parcel", "Courier")]
    assert any(c.role == "ANCHOR" and c.anchor_target for c in r.clauses), "the 'after' clause is an anchor, not a new task"
    assert [n for n, _ in steps(run(SUCCESS_TEXTS["gerund"]))] == ["Receive Form", "Check Form", "Sign Form"]
    r = run(SUCCESS_TEXTS["after_trigger"])
    assert r.start.name == "Payment Received" and len(r.model.tasks) == 2

    r = run("After the courier ships the parcel, the clerk prints the label. "
            "After the clerk prints the label, the courier ships the parcel.")
    assert r.status == "needs_clarification" and "ORDER_CONFLICT" in types(r)
    assert_no_model(r)

    r = run("The clerk checks the form. After the payment is received, the accountant issues a receipt.")
    assert r.status == "needs_clarification" and types(r) == ["UNANCHORED_EVENT"]
    assert_no_model(r)

    r = run("The clerk checks the form. The courier ships the parcel and the process ends. The clerk archives the form.")
    assert r.status == "needs_clarification" and "ORDER_CONFLICT" in types(r), "an end before later steps is a conflict"
    print("Ordering: 'before' reorders, 'after' anchors, gerunds, conflicts and unanchored events reported")


# -------------------------------------------------------------
# Unsupported constructs
# -------------------------------------------------------------

def test_unsupported_constructs_are_never_flattened():
    print()
    original_compile = extractor.compile_sequence

    def forbidden(*args, **kwargs):
        raise AssertionError("compile_sequence must not be called for unsupported constructs")

    extractor.compile_sequence = forbidden
    try:
        declined = 0
        # Regression guard for constructs with EXPLICIT cues. Implicit conditions (category 'implicit_condition')
        # are measured by the benchmark (python -m benchmark.run_benchmark --mode engine), where flattening is reported.
        for case in cases().values():
            if case.scope() != "unsupported" or "implicit_condition" in case.categories:
                continue
            result = run(case.text)
            assert result.status in ("unsupported_construct", "out_of_scope"), f"{case.id}: {result.status}"
            assert_no_model(result)
            assert result.unsupported, f"{case.id}: no construct reported"
            for u in result.unsupported:
                assert case.text[u.marker.start:u.marker.end] == u.marker.text
            declined += 1
    finally:
        extractor.compile_sequence = original_compile

    kinds = lambda text: {u.kind for u in run(text).unsupported}
    phases = lambda text: {u.kind: u.planned_phase for u in run(text).unsupported}
    all_cases = cases()
    assert "CONDITIONAL" in kinds(all_cases["TC-V1-02"].text) and phases(all_cases["TC-V1-02"].text)["CONDITIONAL"] == "P2"
    assert "PARALLEL" in kinds(all_cases["TC-V1-03"].text) and phases(all_cases["TC-V1-08"].text)["PARALLEL"] == "P3"
    assert {"LOOP", "CONDITIONAL"} <= kinds(all_cases["TC-V1-04"].text)
    assert "OUT_OF_SCOPE" in kinds(all_cases["DEV-12"].text)

    r = run("The clerk checks the form. The clerk resolves the complaint within five days.")
    assert r.status == "out_of_scope" and [u.kind for u in r.unsupported] == ["OUT_OF_SCOPE"]
    assert_no_model(r)

    # Decisions written without 'if' must not become a sequence of mutually exclusive steps
    for text in ("The clerk checks the request. The manager approves or rejects the request.",
                 "The clerk checks the request. The manager either approves the request or returns it to the clerk.",
                 "The clerk packs the order or the courier collects it.",
                 "The clerk checks the request. Approved requests are forwarded to finance by the clerk."):
        r = run(text)
        assert r.status == "unsupported_construct" and "CONDITIONAL" in {u.kind for u in r.unsupported}, \
            f"{text!r} was not declined: {r.status}"
        assert_no_model(r)
    assert run("The clerk packs the order and the courier collects it.").status == "ok", "'and' is a sequence"
    assert run("The clerk checks the form or the receipt and files it.").status == "ok", "noun-level 'or' is not a decision"
    print(f"Unsupported: {declined} benchmark cases declined before compilation; kinds and planned phases reported; "
          "timer -> out_of_scope")


# -------------------------------------------------------------
# Clarification cases
# -------------------------------------------------------------

def test_ambiguous_actors_and_pronouns():
    expectations = {
        "The finance officer checks the budget. The legal officer reviews the terms. The officer signs the contract.":
            ("AMBIGUOUS_REFERENCE", ["Finance Officer", "Legal Officer"]),
        "The analyst sends the report to the manager. He signs it.": ("AMBIGUOUS_PRONOUN", ["Analyst", "Manager"]),
        "The clerk attaches the receipt to the invoice. She files it.": ("AMBIGUOUS_PRONOUN", ["receipt", "invoice"]),
        "The clerk checks the form. The form is archived.": ("UNKNOWN_ACTOR", []),
        "The form is checked.": ("UNKNOWN_ACTOR", []),
    }
    for text, (kind, candidates) in expectations.items():
        r = run(text)
        assert r.status == "needs_clarification", f"{text!r}: {r.status}"
        assert_no_model(r)
        match = [a for a in r.ambiguities if a.type == kind]
        assert match and match[0].candidates == candidates, f"{text!r}: {[(a.type, a.candidates) for a in r.ambiguities]}"
        for a in r.ambiguities:
            for s in a.evidence:
                assert text[s.start:s.end] == s.text
    print("Ambiguous references, actor pronouns, object pronouns and unknown actors -> needs_clarification")


def test_generic_actor_policy():
    r = run(SUCCESS_TEXTS["generic"])
    assert r.status == "ok" and {a for _, a in steps(r)} == {"Staff"}
    assert [a.provenance for a in r.actors] == ["inferred_generic"]
    r = run(SUCCESS_TEXTS["trigger"])
    assert all(a.provenance in ("explicit", "passive_agent") for a in r.actors), "explicit actors are marked explicit"
    print("Generic 'Staff' only with process context and no named actor; provenance distinguishes inferred actors")


def test_joint_actors():
    r = run("HR and IT set up the account. The manager approves the setup.")
    assert r.status == "needs_clarification" and types(r) == ["JOINT_ACTORS"]
    assert r.ambiguities[0].candidates == ["HR", "IT"], "no actor of a joint activity may be dropped"
    assert_no_model(r)
    print("Joint actors reported with every actor named")


def test_negation_and_modality():
    for text, kind in (("The clerk checks the form. The supervisor does not sign the report.", "NEGATED_ACTIVITY"),
                       ("The clerk checks the form. The analyst may review the file.", "HEDGED_ACTIVITY"),
                       ("The clerk checks the form. The analyst sometimes reviews the file.", "HEDGED_ACTIVITY")):
        r = run(text)
        assert r.status == "needs_clarification" and types(r) == [kind], f"{text!r}: {types(r)}"
        assert_no_model(r)
    r = run("The tier-2 engineer diagnoses and fixes the issue. The engineer closes the ticket.")
    assert r.status == "ok", "the synthetic 'will' of a parse repair is not treated as modality"
    print("Negated and hedged activities -> needs_clarification; repaired sentences are not hedged")


def test_unparseable_clauses():
    r = run("The clerk checks the form. The final approval of the purchase order.")
    assert r.status == "needs_clarification" and types(r) == ["UNPARSEABLE_CLAUSE"]
    assert_no_model(r)

    original = linguistics._base_form
    linguistics._base_form = lambda word: word[:-2]  # forces the parse-repair safety checks to fail
    try:
        r = run("The tier-2 engineer diagnoses and fixes the issue. The clerk files the report.")
    finally:
        linguistics._base_form = original
    assert r.status == "needs_clarification" and "UNPARSEABLE_CLAUSE" in types(r)
    assert r.repairs and not r.repairs[0].accepted
    assert_no_model(r)

    r = run(SUCCESS_TEXTS["list"])
    assert r.status == "ok" and any(c.detail == "heading" for c in r.clauses), "a heading is not a failure"
    print("Verbless sentences and failed parse repairs -> needs_clarification; headings accounted as headings")


def test_no_process_found():
    for text in ("", "   ", "The company has 200 employees and an office in Pune."):
        r = run(text)
        assert r.status == "no_process_found", f"{text!r}: {r.status}"
        assert_no_model(r)
    print("Empty and non-process text -> no_process_found")


def test_coordination_by_business_meaning():
    r = run(SUCCESS_TEXTS["combine"])
    assert steps(r)[0] == ("Categorize and Triage Ticket", "Support Agent")
    first = r.root.children[0]
    assert first.coordination.policy == "combined" and "classification" in first.coordination.rule

    r = run(SUCCESS_TEXTS["handoff"])
    assert [n for n, _ in steps(r)] == ["Fill Out Form", "Hand Over Form", "File Form"]
    assert r.root.children[1].coordination.policy == "separate"
    assert "communication" in r.root.children[1].coordination.rule

    r = run("The loan officer rejects the application and sends a denial notice to the applicant.")
    assert [n for n, _ in steps(r)] == ["Reject Application", "Send Denial Notice"]

    r = run("The supervisor reviews the draft and writes feedback. The student revises the draft.")
    assert [n for n, _ in steps(r)][:2] == ["Review Draft", "Write Feedback"], \
        "different activity classes stay separate even with the same actor"

    r = run("The engineer diagnoses and fixes the issue. The engineer closes the ticket.")
    assert steps(r)[0] == ("Diagnose and Fix Issue", "Engineer")
    print("Coordinated verbs combined only for one business activity; handoffs, outcomes and different classes split")


# -------------------------------------------------------------
# Evidence, validators, compiler, determinism
# -------------------------------------------------------------

def _success_corpus():
    all_cases = cases()
    return [all_cases[c].text for c in sorted(P1_SCOPE)] + list(SUCCESS_TEXTS.values())


def test_evidence_and_coverage():
    for text in _success_corpus():
        r = run(text)
        assert r.status == "ok", f"{text!r}: {r.status} {types(r)}"
        assert len(r.model.tasks) == len(r.root.children)
        actor_names = {a.id: a.name for a in r.actors}
        for task, activity in zip(r.model.tasks, r.root.children):
            assert task.name == activity.name and task.actor == actor_names[activity.actor_id]
            ev = activity.evidence
            for s in [ev.clause, ev.predicate, ev.actor, ev.object, ev.recipient] + list(ev.markers):
                if s is not None:
                    assert text[s.start:s.end] == s.text, f"evidence span mismatch {s}"
            assert ev.predicate.text, "every activity has its verb as evidence"
        assert r.coverage["unaccounted"] == 0 and r.coverage["clauses"] == len(r.clauses)
        for c in r.clauses:
            assert text[c.clause.start:c.clause.end] == c.clause.text
        if r.start.evidence:
            assert text[r.start.evidence.start:r.start.evidence.end] == r.start.evidence.text
        if r.end.evidence:
            assert text[r.end.evidence.start:r.end.evidence.end] == r.end.evidence.text
    print(f"Evidence: every task of {len(_success_corpus())} successful extractions traces to original-text spans; "
          "every clause classified")


def test_both_validators_and_failure_path():
    for text in _success_corpus():
        r = run(text)
        assert validate_process(r.model)["valid"] and validate_semantics(r.model)["status"] == "valid"
        assert r.validation["structural_valid"] and r.validation["semantic_status"] == "valid"

    original = extractor.validate_semantics
    extractor.validate_semantics = lambda model: {"status": "invalid", "valid": False, "errors": ["[TEST] forced"]}
    try:
        r = run(SUCCESS_TEXTS["implicit_end"])
    finally:
        extractor.validate_semantics = original
    assert r.status == "validation_failed" and r.model is None, "a model failing a validator is never returned"
    print("Validators: all successful models pass validate_process and validate_semantics; failures return no model")


def test_compiler_guards():
    good = run(SUCCESS_TEXTS["implicit_end"])
    try:
        compile_sequence("not a sequence", good.actors, good.start, good.end)
    except CompilationError:
        pass
    else:
        raise AssertionError("the compiler must reject non-sequence input")
    bad = Sequence(children=[good.root.children[0].model_copy(update={"actor_id": None})])
    try:
        compile_sequence(bad, good.actors, good.start, good.end)
    except CompilationError:
        pass
    else:
        raise AssertionError("the compiler must reject an activity without an actor")
    try:
        compile_sequence(Sequence(children=[]), [], StartEvent(name="S"), EndEvent(name="E"))
    except CompilationError:
        pass
    else:
        raise AssertionError("the compiler must reject an empty sequence")
    print("Compiler: rejects non-sequence roots, actorless activities and empty sequences")


def _digest(texts):
    payload = [run(t).model_dump(mode="json") for t in texts]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _determinism_corpus():
    return [c.text for c in cases().values()] + list(SUCCESS_TEXTS.values())


def test_determinism():
    texts = _determinism_corpus()
    first, second = _digest(texts), _digest(texts)
    assert first == second, "repeated extraction differs"
    out = subprocess.run([sys.executable, "-c", "import test_engine_extraction as T; print(T._digest(T._determinism_corpus()))"],
                         cwd=BACKEND_DIR, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == first, "extraction differs between processes"
    print(f"Determinism: {len(texts)} texts give identical results within and across processes (sha256 {first[:12]}...)")


def run_all():
    tests = [
        test_sequential_cases_match_gold,
        test_paraphrases_give_the_same_process,
        test_start_and_end_events,
        test_before_after_ordering,
        test_unsupported_constructs_are_never_flattened,
        test_ambiguous_actors_and_pronouns,
        test_generic_actor_policy,
        test_joint_actors,
        test_negation_and_modality,
        test_unparseable_clauses,
        test_no_process_found,
        test_coordination_by_business_meaning,
        test_evidence_and_coverage,
        test_both_validators_and_failure_path,
        test_compiler_guards,
        test_determinism,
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
        print(f"{len(failures)} of {len(tests)} ENGINE EXTRACTION TESTS FAILED")
        sys.exit(1)
    print(f"ALL {len(tests)} ENGINE EXTRACTION TESTS PASSED")


if __name__ == "__main__":
    run_all()

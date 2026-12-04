"""
Tests for clause frames and reference resolution (P1 Step 3):
engine/clauses.py, engine/references.py.

Covers semantic roles in active and passive voice, phrasal and coordinated verbs,
control and light verbs, nominal activities, before/after and relative clauses,
recipients, recorded discourse markers, the actor registry (aliases, organisational
suffixes, shortened names), pronouns, the generic-actor / UNKNOWN_ACTOR policy,
paraphrase invariance, negative cases where ambiguity must be reported instead of a
guess, evidence spans and determinism.

Run from the backend directory with the project venv:
    %LOCALAPPDATA%\\venvs\\bpmn-project-p1\\Scripts\\python.exe test_engine_references.py
"""

import glob
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from engine.clauses import extract_all_frames, frame_to_dict
from engine.linguistics import analyze
from engine.references import apply_actor_policy, is_agentive, resolve_references


BACKEND_DIR = Path(__file__).resolve().parent


# -------------------------------------------------------------
# Helpers
# -------------------------------------------------------------

def frames_of(text):
    return extract_all_frames(analyze(text))


def frame(text, lemma, occurrence=0):
    found = [f for f in frames_of(text) if f.lemma == lemma]
    assert len(found) > occurrence, f"no frame '{lemma}' in {[f.lemma for f in frames_of(text)]}"
    return found[occurrence]


def txt(mention):
    return mention.span.text if mention is not None else None


def resolve(text, policy=False):
    frames = frames_of(text)
    resolution = resolve_references(frames)
    if policy:
        resolution = apply_actor_policy(resolution, frames, [f.clause_id for f in frames if is_agentive(f)])
    return frames, resolution


def actor_of(frames, resolution, lemma):
    f = next(f for f in frames if f.lemma == lemma)
    actor = resolution.actor_for(f.clause_id)
    return actor.name if actor else None


def triples(text):
    frames, resolution = resolve(text)
    return [(f.lemma, actor_of(frames, resolution, f.lemma) if resolution.actor_for(f.clause_id) else None,
             f.patient.norm if f.patient else None)
            for f in frames if is_agentive(f)]


def benchmark_texts():
    return [json.loads(Path(p).read_text(encoding="utf-8"))["text"]
            for p in sorted(glob.glob(str(BACKEND_DIR / "benchmark" / "cases" / "*" / "*.json")))]


# -------------------------------------------------------------
# Clause frames
# -------------------------------------------------------------

def test_active_and_passive_roles():
    f = frame("The receptionist confirms the booking.", "confirm")
    assert (f.voice, txt(f.agent), f.agent_source, txt(f.patient)) == ("active", "receptionist", "subject", "booking")

    f = frame("The booking is confirmed by the receptionist.", "confirm")
    assert (f.voice, txt(f.agent), f.agent_source, txt(f.patient)) == ("passive", "receptionist", "passive_by", "booking")

    f = frame("The booking gets confirmed by the receptionist.", "confirm")
    assert (f.voice, txt(f.agent)) == ("passive", "receptionist")

    f = frame("The employee is notified.", "notify")
    assert f.voice == "passive" and f.agent is None and txt(f.patient) == "employee", \
        "an agentless passive must not invent an agent; the grammatical subject is the patient"
    print("Roles: active subject/object, passive 'by' agent, 'get' passive, agentless passive")


def test_phrasal_and_coordinated_verbs():
    frames = frames_of("The applicant fills out the form and hands it over to the clerk.")
    fill, hand = frames
    assert (fill.lemma, fill.particle, txt(fill.agent), txt(fill.patient)) == ("fill", "out", "applicant", "form")
    assert (hand.lemma, hand.particle, txt(hand.agent), hand.agent_source) == ("hand", "over", "applicant", "inherited_coordination")
    assert txt(hand.recipient) == "clerk"

    frames = frames_of("The tier-2 engineer diagnoses and fixes the issue, and then the support agent emails the resolution to the customer.")
    diagnose, fix, email = frames
    assert txt(diagnose.agent) == "tier-2 engineer" and txt(diagnose.patient) == "issue" \
        and diagnose.patient_source == "shared_with_conjunct"
    assert txt(fix.agent) == "tier-2 engineer" and fix.agent_source == "inherited_coordination"
    assert txt(email.agent) == "support agent" and email.agent_source == "preverbal_noun", \
        "the emailing is done by the support agent, never inherited from the engineer"

    check, approve = frames_of("The form is checked and approved by the manager.")
    assert check.agent is None, "the 'by' phrase is only attached to the last verb; it is not copied backwards"
    assert txt(approve.agent) == "manager" and approve.voice == "passive" and txt(approve.patient) == "form"
    print("Phrasal verbs, inherited subjects, shared objects, own subject after 'and then', coordinated passive")


def test_negation_modality_and_repair_tokens():
    f = frame("The supervisor does not sign the report.", "sign")
    assert f.negated and f.negation_span.text == "not"
    f = frame("The analyst may review the file.", "review")
    assert f.modal == "may" and ("hedge",) in [m.categories for m in f.markers]
    for f in frames_of("The tier-2 engineer diagnoses and fixes the issue."):
        assert f.modal is None, "the synthetic 'will' of a parse repair must never become modality"
        assert f.repaired
    print("Negation and modality recorded; synthetic repair tokens never count as modality")


def test_control_light_and_nominal_activities():
    frames = frames_of("The manager reviews the file and decides to approve it.")
    assert [f.lemma for f in frames] == ["review", "approve"], "the control verb hands its clause to the complement"
    approve = frames[1]
    assert approve.control_verb == "decide" and txt(approve.agent) == "manager" and approve.agent_source == "control_subject"

    file_frame = frame("The supervisor asks the clerk to file the report.", "file")
    assert txt(file_frame.agent) == "clerk" and file_frame.agent_source == "control_object"

    f = frame("The branch manager makes the final lending decision.", "make")
    assert f.light_verb and txt(f.patient) == "final lending decision"

    f = frame("Approval of the budget is then obtained from the finance director.", "obtain")
    assert f.nominal_activity == "approve" and txt(f.nominal_object) == "budget"
    assert txt(f.agent) == "finance director" and f.agent_source == "nominal_source"
    print("Control verbs, object control, light verbs and nominal activities")


def test_subordinate_and_relative_clauses():
    ship, prnt = frames_of("Before the courier ships the parcel, the clerk prints the label.")
    assert (ship.lemma, txt(ship.agent), ship.dep, ship.governor) == ("ship", "courier", "advcl", prnt.predicate)
    assert any("temporal_before" in m.categories for m in ship.markers + prnt.markers)

    receive, check = frames_of("After receiving the form, the clerk checks it.")
    assert (receive.lemma, txt(receive.agent), receive.agent_source) == ("receive", "clerk", "inherited_gerund")

    receive, check = frames_of("The clerk who receives the form checks it.")
    assert txt(receive.agent) == "clerk" and receive.agent_source == "relative_antecedent"

    f = frame("The clerk sends the customer an invoice.", "send")
    assert txt(f.recipient) == "customer" and txt(f.patient) == "invoice"
    print("Before/after clauses, gerund clauses, relative clauses and indirect objects")


def test_markers_are_recorded_not_interpreted():
    cases = {
        "Then the clerk archives the file.": "sequence",
        "The clerk checks the form while the manager signs the contract.": "parallel",
        "If the claim is complete, the officer approves it.": "conditional",
        "Otherwise, the officer rejects the claim.": "conditional",
        "The editor reviews the draft again.": "loop",
        "The clerk resolves the complaint within five days.": "timer",
        "The analyst sometimes reviews the file.": "hedge",
        "At the same time, the clerk prints the label.": "parallel",
        "Before the courier ships the parcel, the clerk prints the label.": "temporal_before",
    }
    for text, category in cases.items():
        cats = {c for f in frames_of(text) for m in f.markers for c in m.categories}
        assert category in cats, f"{text!r}: expected marker category {category}, got {cats}"
    print(f"Markers: {len(cases)} discourse cues recorded with their grammatical role")


# -------------------------------------------------------------
# Actor registry and references
# -------------------------------------------------------------

def test_actor_registry_and_aliases():
    tc02 = ("An employee submits an expense claim. The department manager reviews the claim. "
            "The manager sends a rejection notice to the employee.")
    frames, r = resolve(tc02)
    assert [a.name for a in r.actors] == ["Employee", "Department Manager"]
    send = next(f for f in frames if f.lemma == "send")
    assert r.assignments[send.clause_id].provenance == "alias" and actor_of(frames, r, "send") == "Department Manager"

    frames, r = resolve("The procurement team requests quotes. Procurement selects a vendor.")
    assert [a.name for a in r.actors] == ["Procurement Team"], "organisational suffix folded after a noun"

    frames, r = resolve("The agent forwards the complaint to the responsible department. The department resolves it.")
    assert actor_of(frames, r, "resolve") == "Responsible Department", "a recipient introduces a name for later aliasing"

    frames, r = resolve("Tier 1 Support investigates the issue. Tier 1 applies standard remediation.")
    assert [a.name for a in r.actors] == ["Tier 1 Support"], "shortened name is an alias"

    frames, r = resolve("The clerk sends the file to the senior clerk. The senior clerk signs it. The clerk archives the receipt.")
    assert [a.name for a in r.actors] == ["Clerk", "Senior Clerk"]
    assert actor_of(frames, r, "archive") == "Clerk", "a short name used before a longer one stays a separate actor"

    frames, r = resolve("The IT administrator configures the account. The tier-2 engineer fixes the issue.")
    assert [a.name for a in r.actors] == ["IT Administrator", "Tier-2 Engineer"]

    for text in ("The process ends.", "This review and revision cycle repeats until the editor approves the draft.",
                 "The form contains the address."):
        frames, r = resolve(text)
        assert all(a.name not in ("Process", "Cycle", "Form") for a in r.actors), f"non-agent became an actor: {text}"
    print("Actor registry: aliases, suffix folding, recipient-introduced names, shortened names, ordering, non-agents")


def test_ambiguity_is_reported_not_guessed():
    frames, r = resolve("The finance officer checks the budget. The legal officer reviews the terms. "
                        "The officer signs the contract.")
    sign = next(f for f in frames if f.lemma == "sign")
    assert r.assignments[sign.clause_id].actor_id is None
    amb = [a for a in r.ambiguities if a.type == "AMBIGUOUS_REFERENCE"]
    assert len(amb) == 1 and amb[0].candidates == ["Finance Officer", "Legal Officer"]

    frames, r = resolve("The analyst sends the report to the manager. He signs it.")
    sign = next(f for f in frames if f.lemma == "sign")
    assert r.assignments[sign.clause_id].actor_id is None
    assert [(a.type, a.candidates) for a in r.ambiguities] == [("AMBIGUOUS_PRONOUN", ["Analyst", "Manager"])]

    frames, r = resolve("He signs the form.")
    assert [a.type for a in r.ambiguities] == ["AMBIGUOUS_PRONOUN"] and r.actors == []

    frames, r = resolve("The clerk checks the form. It approves the request.")
    assert [a.type for a in r.ambiguities] == ["AMBIGUOUS_PRONOUN"], "'it' cannot refer to a person"
    print("Ambiguous references and pronouns are reported with candidates; no actor is invented")


def test_pronoun_resolution():
    frames, r = resolve("The analyst prepares the report. She sends it to the manager.")
    send = next(f for f in frames if f.lemma == "send")
    assert actor_of(frames, r, "send") == "Analyst" and r.assignments[send.clause_id].provenance == "pronoun"
    assert r.object_assignments[send.clause_id].rule == "pronoun_single_candidate"
    assert next(o for o in r.objects if o.id == r.object_assignments[send.clause_id].object_id).name == "report"

    frames, r = resolve("The form is sent to the manager. She signs it.")
    assert actor_of(frames, r, "sign") == "Manager", "a single person introduced as recipient can be the antecedent"
    print("Pronouns (actors and objects) resolved only with a single compatible antecedent")


def test_generic_actor_and_unknown_actor_policy():
    tc10 = ("Incoming inquiries are evaluated. If acceptable, the inquiry is processed and confirmed. "
            "Otherwise, it is sent back for modification.")
    frames, r = resolve(tc10, policy=True)
    assert [(a.name, a.provenance) for a in r.actors] == [("Staff", "inferred_generic")]
    assert all(r.assignments[f.clause_id].provenance == "inferred_generic" for f in frames if is_agentive(f))
    assert r.ambiguities == []

    frames, r = resolve("The clerk checks the form. The form is archived.", policy=True)
    assert [a.name for a in r.actors] == ["Clerk"], "no generic actor when an actor is named"
    archive = next(f for f in frames if f.lemma == "archive")
    assert r.assignments[archive.clause_id].actor_id is None
    unknown = [a for a in r.ambiguities if a.type == "UNKNOWN_ACTOR"]
    assert len(unknown) == 1 and unknown[0].evidence[0].text == "The form is archived"

    frames, r = resolve("The booking is confirmed by the receptionist. The nurse records the vital signs.", policy=True)
    assert {(a.name, a.provenance) for a in r.actors} == {("Receptionist", "passive_agent"), ("Nurse", "explicit")}
    print("Policy: 'Staff' (inferred_generic) only when no actor is named; otherwise UNKNOWN_ACTOR")


def test_activity_filter_for_actor_introduction():
    tc06 = ("A compliance officer verifies the compliance documents. If documents are missing or invalid, the "
            "compliance officer requests updated documents from the vendor.")
    frames, r = resolve(tc06)
    assert "Documents" in [a.name for a in r.actors], "without activity information every agentive clause counts"
    activities = [f.clause_id for f in frames if f.lemma != "miss"]
    r = resolve_references(frames, activity_clause_ids=activities)
    assert "Documents" not in [a.name for a in r.actors]
    miss = next(f for f in frames if f.lemma == "miss")
    assert r.assignments[miss.clause_id].status == "not_activity"
    print("Only activity clauses introduce actors when the activity list is supplied (used from Step 4)")


def test_paraphrase_invariance():
    groups = {
        "TC-V1-01": [
            "A customer places an order on the web portal. The sales representative verifies the order details. Then, the warehouse employee packs the items. Finally, the courier delivers the package to the customer, and the process completes.",
            "An order is placed on the web portal by a customer. The order details are verified by the sales representative. Then, the items are packed by the warehouse employee. Finally, the package is delivered to the customer by the courier, and the process completes.",
            "1. The customer places an order on the web portal.\n2. The sales representative verifies the order details.\n3. The warehouse employee packs the items.\n4. The courier delivers the package to the customer.",
        ],
        "TC-V1-05": [
            "A customer submits a commercial loan application. A loan intake officer reviews the documentation for completeness. Next, a credit analyst assesses the financial risk profile. After risk assessment, the branch manager makes the final lending decision. Finally, the loan administrator issues the loan agreement package to the customer, and the process ends.",
            "A commercial loan application is submitted by a customer. The documentation is reviewed for completeness by a loan intake officer. Next, the financial risk profile is assessed by a credit analyst. After risk assessment, the final lending decision is made by the branch manager. Finally, the loan agreement package is issued to the customer by the loan administrator, and the process ends.",
        ],
        "DEV-02": [
            "A patient books an appointment through the online portal. The booking is confirmed by the receptionist. On the day of the visit, the nurse records the patient's vital signs. Afterwards, the patient is examined by the doctor. The doctor then writes a prescription, and the process ends.",
            "A patient books an appointment through the online portal. The receptionist confirms the booking. On the day of the visit, the nurse records the patient's vital signs. Afterwards, the doctor examines the patient. The doctor then writes a prescription, and the process ends.",
        ],
    }
    for name, texts in groups.items():
        results = [triples(t) for t in texts]
        for other in results[1:]:
            assert other == results[0], f"{name} paraphrases differ:\n{results[0]}\n{other}"
        print(f"Paraphrases {name}: {len(texts)} wordings -> identical (verb, actor, object) triples {len(results[0])} steps")


# -------------------------------------------------------------
# Evidence, robustness, determinism
# -------------------------------------------------------------

def test_evidence_spans_match_original_text():
    texts = benchmark_texts() + [
        "The applicant fills out the form and hands it over to the clerk.",
        "Approval of the budget is then obtained from the finance director.",
        "The customer’s request is reviewed by the “senior” analyst.",
    ]
    checked = 0
    for text in texts:
        analysis = analyze(text)
        frames = extract_all_frames(analysis)
        sentences = {s.index: s.span for s in analysis.sentences}
        for f in frames:
            spans = [f.clause_span, f.predicate_span, f.particle_span, f.negation_span, f.modal_span, f.control_span]
            spans += [m.span for m in (f.agent, f.patient, f.recipient, f.nominal_object) if m is not None]
            spans += [m.span for m in f.agent_conjuncts] + [m.span for _, m in f.prep_args] + [m.span for m in f.markers]
            for s in spans:
                if s is None:
                    continue
                assert text[s.start:s.end] == s.text, f"span mismatch {s} in {text!r}"
                sent = sentences[f.sentence_index]
                assert sent.start <= s.start and s.end <= sent.end, f"span {s} outside its sentence"
                checked += 1
        resolution = resolve_references(frames)
        for actor in resolution.actors:
            for s in actor.mentions:
                assert text[s.start:s.end] == s.text
        for amb in resolution.ambiguities:
            for s in amb.evidence:
                assert text[s.start:s.end] == s.text
    print(f"Evidence: {checked} frame spans across {len(texts)} texts equal the original text")


def test_benchmark_texts_are_processed():
    for text in benchmark_texts():
        analysis = analyze(text)
        frames = extract_all_frames(analysis)
        assert {f.sentence_index for f in frames} == {s.index for s in analysis.sentences}, \
            "every sentence must yield at least one clause frame"
        resolve_references(frames)
    print(f"All {len(benchmark_texts())} benchmark texts produce frames for every sentence")


def _digest(texts):
    payload = []
    for t in texts:
        frames = extract_all_frames(analyze(t))
        payload.append({"frames": [frame_to_dict(f) for f in frames], "refs": resolve_references(frames).to_dict()})
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def test_determinism():
    texts = benchmark_texts()
    first, second = _digest(texts), _digest(texts)
    assert first == second, "repeated extraction differs"
    out = subprocess.run([sys.executable, "-c", "import test_engine_references as T; print(T._digest(T.benchmark_texts()))"],
                         cwd=BACKEND_DIR, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == first, "extraction differs between processes"
    print(f"Determinism: identical frames and references within and across processes (sha256 {first[:12]}...)")


def run_all():
    tests = [
        test_active_and_passive_roles,
        test_phrasal_and_coordinated_verbs,
        test_negation_modality_and_repair_tokens,
        test_control_light_and_nominal_activities,
        test_subordinate_and_relative_clauses,
        test_markers_are_recorded_not_interpreted,
        test_actor_registry_and_aliases,
        test_ambiguity_is_reported_not_guessed,
        test_pronoun_resolution,
        test_generic_actor_and_unknown_actor_policy,
        test_activity_filter_for_actor_introduction,
        test_paraphrase_invariance,
        test_evidence_spans_match_original_text,
        test_benchmark_texts_are_processed,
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
        print(f"{len(failures)} of {len(tests)} ENGINE REFERENCE TESTS FAILED")
        sys.exit(1)
    print(f"ALL {len(tests)} ENGINE REFERENCE TESTS PASSED")


if __name__ == "__main__":
    run_all()

"""
Tests for the engine's linguistic layer (P1 Step 2):
engine/ir.py, engine/lexicon.py, engine/preprocess.py, engine/linguistics.py.

Covers offset preservation, lazy single model loading, sentence segmentation,
parse structures (passive voice, phrasal verbs, coordinated verbs, negation,
modality, before/after clauses, numbered lists), parse-repair acceptance and
safety rejection, evidence spans against the original text, and determinism.

Run from the backend directory with the project venv:
    %LOCALAPPDATA%\\venvs\\bpmn-project-p1\\Scripts\\python.exe test_engine_linguistics.py
"""

import glob
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from pydantic import ValidationError

import engine.linguistics as linguistics
from engine.ir import Span
from engine.lexicon import _build_verbs, _load_json, get_lexicon
from engine.linguistics import analyze, get_nlp, model_load_count
from engine.preprocess import preprocess


BACKEND_DIR = Path(__file__).resolve().parent


# -------------------------------------------------------------
# Helpers
# -------------------------------------------------------------

def only_sentence(text):
    analysis = analyze(text)
    assert len(analysis.sentences) == 1, f"expected one sentence, got {[s.span.text for s in analysis.sentences]}"
    return analysis.sentences[0]


def tok(sentence, text, occurrence=0):
    matches = [t for t in sentence.tokens if t.text == text]
    assert len(matches) > occurrence, f"token {text!r} not found in {[t.text for t in sentence.tokens]}"
    return matches[occurrence]


def head_text(sentence, token):
    return sentence.tokens[token.head].text


def assert_spans_match_original(analysis):
    original = analysis.prepared.original
    for seg in analysis.prepared.segments:
        assert seg.matches(original), f"segment span mismatch: {seg}"
    for sentence in analysis.sentences:
        assert sentence.span.matches(original), f"sentence span mismatch: {sentence.span}"
        for t in sentence.tokens:
            if t.synthetic:
                assert t.span is None, "synthetic tokens must have no source span"
                continue
            assert t.span is not None, f"non-synthetic token {t.text!r} has no span"
            assert original[t.span.start:t.span.end] == t.span.text == t.text, \
                f"token span mismatch: {t.text!r} vs {original[t.span.start:t.span.end]!r}"
            assert sentence.span.start <= t.span.start and t.span.end <= sentence.span.end
        covering = sentence.span_of(range(len(sentence.tokens)))
        assert covering is not None and covering.matches(original)
    for repair in analysis.repairs:
        assert repair.sentence.matches(original)
        for target in repair.targets:
            assert target.matches(original)
        for m in repair.mapping:
            if m.original is not None:
                assert m.original.matches(original)
    for issue in analysis.issues:
        for span in issue.evidence:
            assert span.matches(original)


def corpus():
    texts = []
    for path in sorted(glob.glob(str(BACKEND_DIR / "benchmark" / "cases" / "*" / "*.json"))):
        texts.append(json.loads(Path(path).read_text(encoding="utf-8"))["text"])
    texts += STRUCTURE_SENTENCES + REPAIR_SENTENCES + CONTROL_SENTENCES + [MESSY_TEXT]
    return texts


MESSY_TEXT = (
    "Order Handling Procedure\n\n"
    "1. The customer’s order is received by the sales team.\n"
    "2) The clerk checks the order\n   and records it in the system.\n"
    "• The manager approves the “priority” orders.\r\n"
    "- Finally, the courier ships the parcel.\n\n"
    "The process ends."
)

STRUCTURE_SENTENCES = [
    "The booking is confirmed by the receptionist.",
    "The employee is notified.",
    "The applicant fills out the form and hands it over to the clerk.",
    "The supervisor does not sign the report.",
    "The analyst may review the file.",
    "Before the courier ships the parcel, the clerk prints the label.",
    "After the payment is received, the accountant issues a receipt.",
]

REPAIR_SENTENCES = [
    "A support agent categorizes and triages the ticket.",
    "The tier-2 engineer diagnoses and fixes the issue, and then the support agent emails the resolution to the customer.",
    "The IT administrator configures the system account and provisions hardware simultaneously.",
    "This review and revision cycle repeats until the editor approves the draft.",
]

CONTROL_SENTENCES = [
    "The clerk records the order.",
    "The manager reviews the claims.",
    "The clerk checks the receipts and invoices carefully.",
    "Purchase Requests",
    "The engineer diagnoses.",
]


# -------------------------------------------------------------
# IR and lexicon
# -------------------------------------------------------------

def test_ir_span_validation():
    span = Span.of("The clerk checks", 4, 9)
    assert span.text == "clerk" and span.matches("The clerk checks")
    for bad in ({"start": 5, "end": 2, "text": ""}, {"start": 0, "end": 3, "text": "ab"}):
        try:
            Span(**bad)
        except ValidationError:
            continue
        raise AssertionError(f"Span accepted invalid data {bad}")
    print("IR spans: bounds and text length validated")


def test_lexicon():
    lex = get_lexicon()
    assert get_lexicon() is lex, "lexicon must be cached"
    assert lex.markers.parallel.subordinators == ("while", "whilst")
    assert lex.verbs.activity_class("triage") == lex.verbs.activity_class("categorize") == "classification"
    assert lex.verbs.activity_class("send") is None and "send" in lex.verbs.communication
    assert lex.verbs.nominalizations["approval"] == "approve"
    assert any(p.search("resolve the complaint within five days") for p in lex.markers.timer_patterns)

    raw = _load_json("verbs.json")
    raw["activity_classes"]["packaging"].append("review")  # 'review' is already in 'assessment'
    try:
        _build_verbs(raw)
    except ValueError as exc:
        assert "two activity classes" in str(exc)
    else:
        raise AssertionError("a verb in two activity classes must be rejected")
    print("Lexicon: loads, cached, validated; cross-class duplicates rejected")


# -------------------------------------------------------------
# Preprocessing and offsets
# -------------------------------------------------------------

def test_preprocess_preserves_offsets():
    prepared = preprocess(MESSY_TEXT)
    assert len(prepared.normalized) == len(MESSY_TEXT)
    changed = {i for s in prepared.substitutions for i in range(s.start, s.end)}
    for i, (a, b) in enumerate(zip(MESSY_TEXT, prepared.normalized)):
        if i not in changed:
            assert a == b, f"unrecorded change at {i}: {a!r} -> {b!r}"
    for s in prepared.substitutions:
        assert MESSY_TEXT[s.start:s.end] == s.original and len(s.replacement) == len(s.original)
    reasons = {s.reason for s in prepared.substitutions}
    assert reasons == {"character normalization", "list marker", "line break inside paragraph"}, reasons

    segments = [s.text for s in prepared.segments]
    assert segments[0] == "Order Handling Procedure"
    assert segments[1] == "The customer’s order is received by the sales team.", segments[1]
    assert segments[2] == "The clerk checks the order\n   and records it in the system.", "wrapped line must stay in one segment"
    assert segments[3] == "The manager approves the “priority” orders."
    assert segments[4] == "Finally, the courier ships the parcel."
    assert segments[5] == "The process ends."
    assert preprocess("   \n\n  ").segments == ()
    print(f"Preprocessing: length preserved, {len(prepared.substitutions)} recorded substitutions, {len(segments)} segments")


def test_numbered_list_segmentation():
    analysis = analyze("1. The customer submits the form.\n2. The clerk checks the form.\n3. The clerk archives it.")
    texts = [s.span.text for s in analysis.sentences]
    assert texts == ["The customer submits the form.", "The clerk checks the form.", "The clerk archives it."], texts
    assert analysis.skipped == []

    analysis = analyze(MESSY_TEXT)
    texts = [s.span.text for s in analysis.sentences]
    assert "1." not in texts and "2)" not in texts
    assert "The clerk checks the order\n   and records it in the system." in texts
    assert_spans_match_original(analysis)
    print("Numbered and bulleted lists: markers removed, one sentence per item, wrapped lines joined")


# -------------------------------------------------------------
# Lazy loading
# -------------------------------------------------------------

def test_lazy_single_model_load():
    script = (
        "import sys; import engine.linguistics as L; "
        "print('spacy' in sys.modules, L.model_load_count()); "
        "a = L.get_nlp(); b = L.get_nlp(); L.analyze('The clerk checks the form.'); "
        "print(a is b, L.model_load_count())"
    )
    out = subprocess.run([sys.executable, "-c", script], cwd=BACKEND_DIR, capture_output=True, text=True, check=True)
    lines = out.stdout.strip().splitlines()
    assert lines[0] == "False 0", f"spaCy must not load on import: {lines}"
    assert lines[1] == "True 1", f"model must load exactly once: {lines}"
    get_nlp()
    assert model_load_count() == 1
    print("spaCy: not imported until first use; model loaded exactly once")


# -------------------------------------------------------------
# Parse structures
# -------------------------------------------------------------

def test_passive_voice():
    s = only_sentence("The booking is confirmed by the receptionist.")
    assert tok(s, "booking").dep == "nsubjpass" and head_text(s, tok(s, "booking")) == "confirmed"
    assert tok(s, "by").dep == "agent"
    assert tok(s, "receptionist").dep == "pobj" and head_text(s, tok(s, "receptionist")) == "by"

    s = only_sentence("The employee is notified.")
    assert tok(s, "employee").dep == "nsubjpass"
    assert not any(t.dep == "agent" for t in s.tokens), "passive without agent must have no agent"
    print("Passive voice: subject, 'by' agent, and agentless passive identified")


def test_phrasal_and_coordinated_verbs():
    s = only_sentence("The applicant fills out the form and hands it over to the clerk.")
    assert tok(s, "out").dep == "prt" and head_text(s, tok(s, "out")) == "fills"
    assert tok(s, "over").dep == "prt" and head_text(s, tok(s, "over")) == "hands"
    assert tok(s, "hands").dep == "conj" and head_text(s, tok(s, "hands")) == "fills"
    assert not any(t.dep == "nsubj" and head_text(s, t) == "hands" for t in s.tokens), \
        "the coordinated verb has no own subject (it is inherited)"
    print("Phrasal verbs (particles) and coordinated verbs identified")


def test_negation_and_modality():
    s = only_sentence("The supervisor does not sign the report.")
    assert tok(s, "not").dep == "neg" and head_text(s, tok(s, "not")) == "sign"
    s = only_sentence("The analyst may review the file.")
    assert tok(s, "may").tag == "MD" and head_text(s, tok(s, "may")) == "review"
    print("Negation and modality attached to their verbs")


def test_before_and_after_clauses():
    s = only_sentence("Before the courier ships the parcel, the clerk prints the label.")
    assert tok(s, "Before").dep == "mark" and head_text(s, tok(s, "Before")) == "ships"
    assert tok(s, "ships").dep == "advcl" and head_text(s, tok(s, "ships")) == "prints"
    s = only_sentence("After the payment is received, the accountant issues a receipt.")
    assert tok(s, "After").dep == "mark" and head_text(s, tok(s, "After")) == "received"
    assert tok(s, "received").dep == "advcl" and head_text(s, tok(s, "received")) == "issues"
    print("Before/after clauses: subordinator and clause attachment identified")


# -------------------------------------------------------------
# Parse repair
# -------------------------------------------------------------

def test_repair_accepts_known_misparses():
    expected_targets = [["categorizes"], ["diagnoses", "fixes"], ["provisions"], ["repeats"]]
    for text, targets in zip(REPAIR_SENTENCES, expected_targets):
        analysis = analyze(text)
        assert analysis.issues == [], f"{text}: {analysis.issues}"
        assert len(analysis.repairs) == 1
        repair = analysis.repairs[0]
        assert repair.accepted and all(repair.checks.values()), repair.checks
        assert [t.text for t in repair.targets] == targets
        assert repair.original_text == text and repair.rewritten_text != text and repair.reason
        assert "".join(m.rewritten_text for m in repair.mapping) == repair.rewritten_text

        s = analysis.sentences[0]
        assert s.parse_source == "repaired" and s.repair is repair
        synthetic = [t for t in s.tokens if t.synthetic]
        assert [t.text for t in synthetic] == ["will"] and synthetic[0].span is None
        for target in targets:
            t = tok(s, target)
            assert t.pos == "VERB", f"{target} should be a verb after repair"
            assert t.span.text == target, "repaired token keeps the ORIGINAL word as its evidence"
        assert_spans_match_original(analysis)

    s = analyze(REPAIR_SENTENCES[1]).sentences[0]
    assert head_text(s, tok(s, "fixes")) == "diagnoses" and tok(s, "fixes").dep == "conj"
    print("Parse repair: 4 known misparses repaired; all safety checks pass; evidence keeps original words")


def test_repair_leaves_controls_unchanged():
    for text in CONTROL_SENTENCES:
        analysis = analyze(text)
        assert analysis.repairs == [] and analysis.issues == [], f"{text}: unexpected repair {analysis.repairs}"
        assert all(s.parse_source == "original" for s in analysis.sentences)
    print("Parse repair: controls, real plural nouns and headings left untouched")


def test_repair_safety_rejects_bad_rewrite():
    text = REPAIR_SENTENCES[1]
    original_base_form = linguistics._base_form
    original_score = linguistics._parse_score
    try:
        # Faulty rewrite: produces a non-word, so the targets cannot become verbs with the expected lemma
        linguistics._base_form = lambda word: word[:-2]
        analysis = analyze(text)
        _assert_rejected(analysis, text, "targets_became_verbs")

        # Rewrite that does not improve the parse must also be rejected
        linguistics._base_form = original_base_form
        linguistics._parse_score = lambda doc: 0
        analysis = analyze(text)
        _assert_rejected(analysis, text, "parse_improved")
    finally:
        linguistics._base_form = original_base_form
        linguistics._parse_score = original_score
    assert analyze(text).repairs[0].accepted, "patches must not leak into later analyses"
    print("Parse repair safety: failed checks reject the repair and report UNPARSEABLE_CLAUSE")


def _assert_rejected(analysis, text, failed_check):
    assert len(analysis.repairs) == 1 and not analysis.repairs[0].accepted
    assert analysis.repairs[0].checks[failed_check] is False
    assert [i.type for i in analysis.issues] == ["UNPARSEABLE_CLAUSE"]
    assert analysis.issues[0].blocking and analysis.issues[0].evidence[0].text == text
    s = analysis.sentences[0]
    assert s.parse_source == "original" and not any(t.synthetic for t in s.tokens), \
        "a rejected repair must keep the original parse"
    assert_spans_match_original(analysis)


# -------------------------------------------------------------
# Evidence and determinism
# -------------------------------------------------------------

def test_evidence_spans_match_original_text():
    count = 0
    for text in corpus():
        analysis = analyze(text)
        assert_spans_match_original(analysis)
        count += sum(len(s.tokens) for s in analysis.sentences)
    print(f"Evidence: every token span of {len(corpus())} texts ({count} tokens) equals the original text")


def _digest(texts):
    payload = json.dumps([analyze(t).to_dict() for t in texts], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def test_determinism():
    texts = corpus()
    first, second = _digest(texts), _digest(texts)
    assert first == second, "repeated analysis in one process differs"
    script = ("import test_engine_linguistics as T; print(T._digest(T.corpus()))")
    out = subprocess.run([sys.executable, "-c", script], cwd=BACKEND_DIR, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == first, "analysis differs between processes"
    print(f"Determinism: identical output within and across processes (sha256 {first[:12]}...)")


def run_all():
    tests = [
        test_ir_span_validation,
        test_lexicon,
        test_preprocess_preserves_offsets,
        test_numbered_list_segmentation,
        test_lazy_single_model_load,
        test_passive_voice,
        test_phrasal_and_coordinated_verbs,
        test_negation_and_modality,
        test_before_and_after_clauses,
        test_repair_accepts_known_misparses,
        test_repair_leaves_controls_unchanged,
        test_repair_safety_rejects_bad_rewrite,
        test_evidence_spans_match_original_text,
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
        print(f"{len(failures)} of {len(tests)} ENGINE LINGUISTICS TESTS FAILED")
        sys.exit(1)
    print(f"ALL {len(tests)} ENGINE LINGUISTICS TESTS PASSED")


if __name__ == "__main__":
    run_all()

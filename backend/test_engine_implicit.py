import json
from engine.extractor import extract_process
from engine.implicit import find_implicit_conditions
from test_deepseek_pipeline import GOOD, run, fake_chat, configured  # noqa: F401
import pipeline

IMPLICIT = [
    "The employee submits an expense claim. Claims above 500 dollars are reviewed by the finance director. The accountant reimburses the employee.",
    "The applicant applies for the scholarship. Eligible applicants are interviewed by the committee. The committee then awards the scholarship.",
    "The citizen applies for a parking permit. The clerk issues permits to district residents only. The clerk files the application.",
    "The customer sends the warranty claim. Claims without a receipt are declined by the service agent. The technician repairs the device.",
]
CONTROLS = [
    "The applicant submits a complete application. The officer files the application.",
    "The administrator sets the submission deadline. The coordinator announces the deadline to the team.",
    "The analyst calculates the total amount. The manager signs the summary.",
]


def test_implicit_conditions_are_never_flattened():
    for t in IMPLICIT:
        r = extract_process(t)
        assert r.status == "unsupported_construct" and r.model is None, t
        assert r.unsupported[0].kind == "CONDITIONAL"


def test_sequential_controls_stay_sequential():
    for t in CONTROLS:
        assert find_implicit_conditions(t) == [], t
        # DEV-C17 ("deadline") is declined by the older timer rule, a known false decline; the new detector must not add to it
        assert extract_process(t).status in ("ok", "out_of_scope"), t
        assert extract_process(t).status != "unsupported_construct", t


def test_company_profile_is_no_process():
    r = extract_process("The company was founded in 1998 and employs 300 people. Its headquarters are located in Pune.")
    assert r.status == "no_process_found" and r.model is None


def test_pipeline_sends_implicit_condition_to_ai(configured, monkeypatch):  # noqa: F811
    calls = fake_chat(monkeypatch, [json.dumps(GOOD)])
    out = run(pipeline.run_extraction(IMPLICIT[0]))
    assert out.source == "deepseek" and len(calls) == 1
    assert "implicit condition" in calls[0][-1]["content"].lower()

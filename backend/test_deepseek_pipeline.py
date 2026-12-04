"""Tests for the DeepSeek client and the engine-first hybrid pipeline. No network access is used."""
import asyncio
import json

import pytest

import deepseek_extractor as ds
import pipeline
from models import BPMNModelResponse

SEQUENTIAL = "An employee submits a leave request. Then the manager reviews the request. Finally HR records the leave."
BRANCHING = ("An employee submits a leave request. The manager reviews the request. "
             "If approved, HR processes the leave. If rejected, the employee is notified and the process ends.")

GOOD = {
    "tasks": [{"id": "task_1", "name": "Submit Request", "actor": "Employee"},
              {"id": "task_2", "name": "Review Request", "actor": "Manager"},
              {"id": "task_3", "name": "Process Leave", "actor": "HR"},
              {"id": "task_4", "name": "Notify Employee", "actor": "Employee"}],
    "events": [{"id": "event_1", "type": "start", "name": "Request Initiated"},
               {"id": "event_2", "type": "end", "name": "Leave Processed"},
               {"id": "event_3", "type": "end", "name": "Request Rejected"}],
    "gateways": [{"id": "gateway_1", "type": "exclusive", "condition": "Approved?"}],
    "sequence_flows": [{"from": "event_1", "to": "task_1"}, {"from": "task_1", "to": "task_2"},
                       {"from": "task_2", "to": "gateway_1"},
                       {"from": "gateway_1", "to": "task_3", "label": "Approved"},
                       {"from": "gateway_1", "to": "task_4", "label": "Rejected"},
                       {"from": "task_3", "to": "event_2"}, {"from": "task_4", "to": "event_3"}],
}
BAD = {**GOOD, "sequence_flows": [f for f in GOOD["sequence_flows"] if f["to"] != "event_3"]}  # task_4 dead-ends


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-" + "a" * 32)


def fake_chat(monkeypatch, replies):
    calls = []

    async def _post(messages):
        calls.append(messages)
        return replies[min(len(calls) - 1, len(replies) - 1)]

    monkeypatch.setattr(ds, "_post_chat", _post)
    return calls


def test_valid_first_attempt_uses_one_call(configured, monkeypatch):
    calls = fake_chat(monkeypatch, [json.dumps(GOOD)])
    model, structural, semantic, attempts = run(ds.extract_with_ai(BRANCHING))
    assert attempts == 1 and len(calls) == 1
    assert structural["valid"] and semantic["status"] == "valid"


def test_validator_errors_are_fed_back_and_fixed(configured, monkeypatch):
    calls = fake_chat(monkeypatch, [json.dumps(BAD), json.dumps(GOOD)])
    model, structural, semantic, attempts = run(ds.extract_with_ai(BRANCHING))
    assert attempts == 2
    assert "Validation errors" in calls[1][-1]["content"]
    assert semantic["status"] == "valid"


def test_garbage_then_good(configured, monkeypatch):
    fake_chat(monkeypatch, ["not json at all", json.dumps(GOOD)])
    _, _, _, attempts = run(ds.extract_with_ai(BRANCHING))
    assert attempts == 2


def test_all_garbage_raises(configured, monkeypatch):
    fake_chat(monkeypatch, ["nope"])
    with pytest.raises(ds.DeepSeekAPIError):
        run(ds.extract_with_ai(BRANCHING))


def test_best_invalid_candidate_returned_after_max_attempts(configured, monkeypatch):
    fake_chat(monkeypatch, [json.dumps(BAD)])
    model, structural, semantic, attempts = run(ds.extract_with_ai(BRANCHING))
    assert attempts == ds.MAX_ATTEMPTS and not (structural["valid"] and semantic["status"] == "valid")


def test_key_is_redacted():
    import os
    os.environ["DEEPSEEK_API_KEY"] = "sk-" + "b" * 32
    assert "b" * 32 not in ds._redact("failed with key sk-" + "b" * 32)
    os.environ["DEEPSEEK_API_KEY"] = ""


def test_engine_handles_sequential_without_ai(configured, monkeypatch):
    calls = fake_chat(monkeypatch, [json.dumps(GOOD)])
    out = run(pipeline.run_extraction(SEQUENTIAL))
    assert out.source == "engine" and out.attempts == 0 and out.valid
    assert calls == []


def test_conditional_text_escalates_to_deepseek(configured, monkeypatch):
    calls = fake_chat(monkeypatch, [json.dumps(GOOD)])
    out = run(pipeline.run_extraction(BRANCHING))
    assert out.source == "deepseek" and out.valid and len(calls) == 1
    assert "pre-analysis" in calls[0][-1]["content"]  # engine findings are passed to the AI


def test_no_process_text_never_calls_ai(configured, monkeypatch):
    calls = fake_chat(monkeypatch, [json.dumps(GOOD)])
    with pytest.raises(pipeline.NoProcessFoundError):
        run(pipeline.run_extraction("The company was founded in 1998 and employs 300 people. Its headquarters are located in Pune."))
    assert calls == []


def test_without_key_falls_back_to_demo(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    out = run(pipeline.run_extraction(BRANCHING))
    assert out.source == "demo"

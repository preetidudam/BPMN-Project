import json
import pytest
from fastapi.testclient import TestClient

import deepseek_extractor as ds
import main
from quota import AIQuota, AIQuotaError, quota
from test_deepseek_pipeline import GOOD, BRANCHING, fake_chat


def test_quota_per_minute_and_day(monkeypatch):
    monkeypatch.setenv("AI_MAX_PER_MINUTE", "2")
    monkeypatch.setenv("AI_DAILY_LIMIT", "3")
    q = AIQuota()
    q.consume(1, now=0); q.consume(1, now=1)
    with pytest.raises(AIQuotaError):
        q.consume(1, now=2)
    q.consume(1, now=100)            # minute window passed
    with pytest.raises(AIQuotaError):
        q.consume(1, now=200)        # daily limit of 3 reached
    q.consume(2, now=200)            # other users unaffected


@pytest.fixture
def client(tmp_path, monkeypatch):
    quota.reset()
    with TestClient(main.app) as c:
        r = c.post("/api/auth/signup", json={"name": "Ref User", "email": f"r{id(c)}@example.com", "password": "secret12"})
        c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        yield c


def test_refine_requires_key(client):
    r = client.post("/api/refine", json={"model": GOOD, "instruction": "add a payment step"})
    assert r.status_code == 503


def test_refine_applies_validated_edit(client, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-" + "a" * 32)
    edited = json.loads(json.dumps(GOOD)); edited["tasks"][2]["name"] = "Process Leave and Update Payroll"
    fake_chat(monkeypatch, [json.dumps(edited)])
    r = client.post("/api/refine", json={"model": GOOD, "instruction": "HR also updates payroll"})
    j = r.json()
    assert r.status_code == 200 and j["valid"] and j["bpmn_xml"]
    assert "Payroll" in j["extracted_data"]["tasks"][2]["name"]


def test_generate_is_quota_limited_only_when_ai_is_used(client, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-" + "a" * 32)
    monkeypatch.setenv("AI_MAX_PER_MINUTE", "1")
    fake_chat(monkeypatch, [json.dumps(GOOD)])
    assert client.post("/api/generate", json={"process_text": BRANCHING}).status_code == 200
    assert client.post("/api/generate", json={"process_text": BRANCHING}).status_code == 429
    seq = "An employee submits a leave request. Then the manager reviews the request. Finally HR records the leave."
    assert client.post("/api/generate", json={"process_text": seq}).status_code == 200  # engine path: no AI, no quota

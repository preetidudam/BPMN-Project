import json
import uuid
from fastapi.testclient import TestClient
from main import app
from database import init_db

init_db()
client = TestClient(app)

def test_api_endpoints():
    print("Testing /api/health...")
    r = client.get("/api/health")
    assert r.status_code == 200
    print("Health response:", r.json())

    # Create / login test user
    uid = str(uuid.uuid4())[:8]
    r_auth = client.post("/api/auth/signup", json={
        "name": f"Tester {uid}",
        "email": f"tester_{uid}@test.com",
        "password": "Password123!"
    })
    assert r_auth.status_code == 201
    auth_token = r_auth.json()["access_token"]
    headers = {"Authorization": f"Bearer {auth_token}"}
    
    print("\nTesting /api/generate-xml with Order Fulfillment payload...")
    payload = {
        "tasks": [
            {"id": "task_1", "name": "Place Order on Web Portal", "actor": "Customer"},
            {"id": "task_2", "name": "Validate Payment", "actor": "System"},
            {"id": "task_3", "name": "Pack Goods", "actor": "Warehouse Staff"},
            {"id": "task_4", "name": "Arrange Carrier Pickup", "actor": "Logistics Team"},
            {"id": "task_5", "name": "Deliver Package", "actor": "Carrier"}
        ],
        "events": [
            {"id": "event_1", "type": "start", "name": "Order Placed"},
            {"id": "event_2", "type": "end", "name": "Order Completed"}
        ],
        "gateways": [
            {"id": "gateway_1", "type": "parallel", "condition": "Split into Packing & Logistics"},
            {"id": "gateway_2", "type": "parallel", "condition": "Synchronize Package Ready for Dispatch"}
        ],
        "sequence_flows": [
            {"from": "event_1", "to": "task_1"},
            {"from": "task_1", "to": "task_2"},
            {"from": "task_2", "to": "gateway_1"},
            {"from": "gateway_1", "to": "task_3"},
            {"from": "gateway_1", "to": "task_4"},
            {"from": "task_3", "to": "gateway_2"},
            {"from": "task_4", "to": "gateway_2"},
            {"from": "gateway_2", "to": "task_5"},
            {"from": "task_5", "to": "event_2"}
        ]
    }
    
    r_xml = client.post("/api/generate-xml", json=payload, headers=headers)
    print("Generate XML status:", r_xml.status_code)
    assert r_xml.status_code == 200, f"Error: {r_xml.text}"
    data = r_xml.json()
    assert data["valid"] is True
    assert data["bpmn_xml"] is not None
    assert "bpmn:definitions" in data["bpmn_xml"]
    assert "bpmndi:BPMNDiagram" in data["bpmn_xml"]
    print("Successfully received BPMN XML (length:", len(data["bpmn_xml"]), ")")
    
    print("\nTesting /api/generate (full pipeline)...")
    r_gen = client.post("/api/generate", json={
        "process_text": "An employee submits a leave request. The manager reviews the request. If approved, HR processes the leave. If rejected, the employee is notified and the process ends."
    }, headers=headers)
    print("Generate full pipeline status:", r_gen.status_code)
    assert r_gen.status_code == 200, f"Error: {r_gen.text}"
    gen_data = r_gen.json()
    assert gen_data["valid"] is True
    assert gen_data["bpmn_xml"] is not None
    print("Full pipeline successfully returned XML and validation!")
    print("\nALL BACKEND API ENDPOINT TESTS PASSED!")

if __name__ == "__main__":
    test_api_endpoints()

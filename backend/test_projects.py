import json
import uuid
from fastapi.testclient import TestClient
from main import app
from database import init_db

init_db()
client = TestClient(app)

SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
                  xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI"
                  xmlns:dc="http://www.omg.org/spec/DD/20100524/DC"
                  xmlns:di="http://www.omg.org/spec/DD/20100524/DI"
                  id="Definitions_1"
                  targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:process id="Process_1" isExecutable="true">
    <bpmn:startEvent id="event_1" name="Order Received">
      <bpmn:outgoing>Flow_1</bpmn:outgoing>
    </bpmn:startEvent>
    <bpmn:task id="task_1" name="Process Order">
      <bpmn:incoming>Flow_1</bpmn:incoming>
      <bpmn:outgoing>Flow_2</bpmn:outgoing>
    </bpmn:task>
    <bpmn:endEvent id="event_2" name="Order Fulfilled">
      <bpmn:incoming>Flow_2</bpmn:incoming>
    </bpmn:endEvent>
    <bpmn:sequenceFlow id="Flow_1" sourceRef="event_1" targetRef="task_1" />
    <bpmn:sequenceFlow id="Flow_2" sourceRef="task_1" targetRef="event_2" />
  </bpmn:process>
  <bpmndi:BPMNDiagram id="BPMNDiagram_1">
    <bpmndi:BPMNPlane id="BPMNPlane_1" bpmnElement="Process_1">
      <bpmndi:BPMNShape id="Shape_event_1" bpmnElement="event_1">
        <dc:Bounds x="160" y="162" width="36" height="36" />
      </bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="Shape_task_1" bpmnElement="task_1">
        <dc:Bounds x="260" y="140" width="120" height="80" />
      </bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="Shape_event_2" bpmnElement="event_2">
        <dc:Bounds x="440" y="162" width="36" height="36" />
      </bpmndi:BPMNShape>
      <bpmndi:BPMNEdge id="Edge_Flow_1" bpmnElement="Flow_1">
        <di:waypoint x="196" y="180" />
        <di:waypoint x="260" y="180" />
      </bpmndi:BPMNEdge>
      <bpmndi:BPMNEdge id="Edge_Flow_2" bpmnElement="Flow_2">
        <di:waypoint x="380" y="180" />
        <di:waypoint x="440" y="180" />
      </bpmndi:BPMNEdge>
    </bpmndi:BPMNPlane>
  </bpmndi:BPMNDiagram>
</bpmn:definitions>"""

def create_user(name_prefix="User"):
    uid = str(uuid.uuid4())[:8]
    email = f"{name_prefix.lower()}_{uid}@example.com"
    r = client.post("/api/auth/signup", json={
        "name": f"{name_prefix} {uid}",
        "email": email,
        "password": "Password123!"
    })
    assert r.status_code == 201
    token = r.json()["access_token"]
    return {"token": token, "email": email, "headers": {"Authorization": f"Bearer {token}"}}

def test_project_crud_and_security():
    print("=" * 60)
    print("TESTING SAVED PROJECTS CRUD, AUTO-SAVE & USER ISOLATION")
    print("=" * 60)

    # 1. Create User A
    user_a = create_user("Alice")
    headers_a = user_a["headers"]

    # 2. Test POST /api/projects (Explicit Save)
    print("\n1. Testing POST /api/projects for Alice...")
    r_create = client.post("/api/projects", json={
        "title": "Alice E-Commerce Order Flow",
        "input_text": "A customer places an order. Warehouse packs goods. Carrier delivers.",
        "bpmn_xml": SAMPLE_XML
    }, headers=headers_a)
    assert r_create.status_code == 201, f"Error: {r_create.text}"
    proj_a = r_create.json()
    assert proj_a["id"] > 0
    assert proj_a["title"] == "Alice E-Commerce Order Flow"
    assert "bpmn:definitions" in proj_a["bpmn_xml"]
    print(f">> Created project #{proj_a['id']}: '{proj_a['title']}'")

    # 3. Test GET /api/projects (List view for Alice)
    print("\n2. Testing GET /api/projects for Alice...")
    r_list = client.get("/api/projects", headers=headers_a)
    assert r_list.status_code == 200
    list_a = r_list.json()
    assert len(list_a) >= 1
    assert any(p["id"] == proj_a["id"] for p in list_a)
    print(f">> Alice has {len(list_a)} saved project(s).")

    # 4. Test GET /api/projects/{id} (Detail view for Alice)
    print("\n3. Testing GET /api/projects/{id} for Alice...")
    r_detail = client.get(f"/api/projects/{proj_a['id']}", headers=headers_a)
    assert r_detail.status_code == 200
    detail_a = r_detail.json()
    assert detail_a["id"] == proj_a["id"]
    assert detail_a["bpmn_xml"] == SAMPLE_XML
    print(f">> Successfully retrieved project details with XML (length: {len(detail_a['bpmn_xml'])})")

    # 5. Test PUT /api/projects/{id} (Update title)
    print("\n4. Testing PUT /api/projects/{id} (Rename)...")
    r_update = client.put(f"/api/projects/{proj_a['id']}", json={
        "title": "Alice Renamed Workflow V2"
    }, headers=headers_a)
    assert r_update.status_code == 200
    assert r_update.json()["title"] == "Alice Renamed Workflow V2"
    print(">> Project successfully renamed!")

    # 6. Test User Isolation (Create User B, verify B cannot see or delete Alice's project)
    print("\n5. Testing Security / User Isolation (Bob accessing Alice's project)...")
    user_b = create_user("Bob")
    headers_b = user_b["headers"]

    # Bob lists projects -> should not see Alice's project
    r_list_b = client.get("/api/projects", headers=headers_b)
    assert r_list_b.status_code == 200
    list_b = r_list_b.json()
    assert all(p["id"] != proj_a["id"] for p in list_b)

    # Bob tries to GET Alice's project -> 404
    r_get_b = client.get(f"/api/projects/{proj_a['id']}", headers=headers_b)
    assert r_get_b.status_code == 404
    print(">> Correctly blocked Bob from viewing Alice's project (404 Not Found)")

    # Bob tries to DELETE Alice's project -> 404
    r_del_b = client.delete(f"/api/projects/{proj_a['id']}", headers=headers_b)
    assert r_del_b.status_code == 404
    print(">> Correctly blocked Bob from deleting Alice's project (404 Not Found)")

    # 7. Test Auto-Save in /api/generate-xml
    print("\n6. Testing Auto-Save in /api/generate-xml for Bob...")
    model_payload = {
        "tasks": [
            {"id": "task_1", "name": "Review Mortgage Application", "actor": "Loan Officer"},
            {"id": "task_2", "name": "Assess Credit Score", "actor": "Risk Analyst"}
        ],
        "events": [
            {"id": "event_1", "type": "start", "name": "Application Received"},
            {"id": "event_2", "type": "end", "name": "Decision Issued"}
        ],
        "gateways": [],
        "sequence_flows": [
            {"from": "event_1", "to": "task_1"},
            {"from": "task_1", "to": "task_2"},
            {"from": "task_2", "to": "event_2"}
        ]
    }
    r_gen_xml = client.post("/api/generate-xml", json=model_payload, headers=headers_b)
    assert r_gen_xml.status_code == 200
    gen_data = r_gen_xml.json()
    assert gen_data["project_id"] is not None
    print(f">> Auto-saved project #{gen_data['project_id']}: '{gen_data['project_title']}' for Bob!")

    # Verify project is in Bob's project list
    r_bob_projects = client.get("/api/projects", headers=headers_b)
    assert len(r_bob_projects.json()) >= 1

    # 8. Test DELETE /api/projects/{id}
    print("\n7. Testing DELETE /api/projects/{id} for Alice...")
    r_del = client.delete(f"/api/projects/{proj_a['id']}", headers=headers_a)
    assert r_del.status_code == 200
    print(">> Deleted Alice's project.")

    # Confirm it's gone
    r_get_deleted = client.get(f"/api/projects/{proj_a['id']}", headers=headers_a)
    assert r_get_deleted.status_code == 404

    print("\n" + "=" * 60)
    print("ALL PROJECT HISTORY & SECURITY TESTS PASSED 100%!")
    print("=" * 60)

if __name__ == "__main__":
    test_project_crud_and_security()

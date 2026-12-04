import xml.etree.ElementTree as ET
import uuid
from fastapi.testclient import TestClient
from main import app
from database import init_db
from process_validator import validate_bpmn_xml, parse_bpmn_xml_to_dict
from bpmn_generator import generate_bpmn_xml
from deepseek_extractor import get_demo_fallback_response

init_db()
client = TestClient(app)

def get_test_auth_headers():
    uid = str(uuid.uuid4())[:8]
    r = client.post("/api/auth/signup", json={
        "name": f"Loop Tester {uid}",
        "email": f"looptester_{uid}@test.com",
        "password": "Password123!"
    })
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

def test_loop3_xml_validation():
    print("=" * 60)
    print("TESTING LOOP 3: XML RE-VALIDATION ENGINE")
    print("=" * 60)

    auth_headers = get_test_auth_headers()

    # 1. Test on a valid BPMN XML model
    valid_model = get_demo_fallback_response("order warehouse")
    valid_xml = generate_bpmn_xml(valid_model)
    
    print("\n1. Validating complete BPMN XML...")
    res_valid = validate_bpmn_xml(valid_xml)
    print(f"Result -> valid: {res_valid['valid']}, elements: {res_valid['element_counts']}")
    assert res_valid["valid"] is True, f"Expected valid XML, got errors: {res_valid['errors']}"
    assert res_valid["element_counts"]["tasks"] == 5
    assert res_valid["element_counts"]["events"] == 2
    assert res_valid["element_counts"]["gateways"] == 2
    assert res_valid["element_counts"]["sequence_flows"] == 9

    # 2. Test with deliberate manual edit: Disconnect flow to End Event
    print("\n2. Testing modified diagram with broken End Event sequence flow...")
    broken_xml_1 = valid_xml.replace(
        '<bpmn:sequenceFlow id="Flow_task_5_event_2_9" sourceRef="task_5" targetRef="event_2" />',
        '<!-- Deleted sequence flow -->'
    )
    res_broken_1 = validate_bpmn_xml(broken_xml_1)
    print(f"Result -> valid: {res_broken_1['valid']}, errors: {res_broken_1['errors']}")
    assert res_broken_1["valid"] is False, "Expected validation failure for disconnected end event"
    assert any("event_2" in err or "unreachable" in err or "end" in err.lower() for err in res_broken_1["errors"])

    # 3. Test with orphan task inserted
    print("\n3. Testing diagram with orphan disconnected task...")
    broken_xml_2 = valid_xml.replace(
        '</bpmn:process>',
        '  <bpmn:task id="orphan_task_99" name="Unconnected Activity" />\n  </bpmn:process>'
    )
    res_broken_2 = validate_bpmn_xml(broken_xml_2)
    print(f"Result -> valid: {res_broken_2['valid']}, errors: {res_broken_2['errors']}")
    assert res_broken_2["valid"] is False, "Expected validation failure for orphan task"
    assert any("orphan_task_99" in err for err in res_broken_2["errors"])

    # 4. Test API endpoint POST /api/validate-xml
    print("\n4. Testing /api/validate-xml API endpoint...")
    resp = client.post("/api/validate-xml", json={"bpmn_xml": valid_xml}, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["valid"] is True
    print(f"API endpoint returned valid={data['valid']}, element_counts={data['element_counts']}")

    print("\nALL LOOP 3 XML VALIDATION TESTS PASSED!")


def test_loop1_and_2_generation_endpoint():
    print("\n" + "=" * 60)
    print("TESTING LOOP 1 & LOOP 2: PIPELINE ENDPOINTS & ATTEMPTS")
    print("=" * 60)

    auth_headers = get_test_auth_headers()

    # Test standard generation with retry tracking
    order_text = "A customer places an order on the web portal. The system validates the payment. Then warehouse staff packs the goods while the logistics team arranges carrier pickup concurrently. Once both packing and pickup scheduling are complete, the carrier delivers the package to the customer and the order is marked completed."
    
    resp = client.post("/api/generate", json={"process_text": order_text}, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    print(f"Pipeline valid={data['valid']}, attempts={data.get('attempts')}, message={data.get('message')}")
    assert data["valid"] is True
    assert data["attempts"] >= 1
    assert data["bpmn_xml"] is not None

    print("\nALL LOOP 1 & LOOP 2 BACKEND TESTS PASSED!")


if __name__ == "__main__":
    test_loop3_xml_validation()
    test_loop1_and_2_generation_endpoint()
